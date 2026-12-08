#!/usr/bin/env python3
import sys, os, re, json, shutil, tempfile, subprocess
from pathlib import Path
from PyQt6.QtCore import QEvent, QIODevice, QSaveFile, QStandardPaths, Qt, QTimer, QProcess, QSettings, QByteArray
from PyQt6.QtWidgets import *
from PyQt6.QtGui import QIcon, QAction
PRESETS=['Audeze','Treble Boost','Bass Boost','Immersive','Competition','Footsteps']+[f'Preset {i} (Custom)' for i in range(1,5)]
NOISE_MODES = ('Off', 'Low', 'High')
FREQ=['32','64','125','250','500','1k','2k','4k','8k','16k']
MAXWELL_PS_USB_ID = '3329:4b19'
def read_version():
 try:
  return Path(__file__).with_name('VERSION').read_text().strip() or 'unknown'
 except OSError:
  return 'unknown'
APP_VERSION = read_version()
class Window(QWidget):
 def __init__(self):
  super().__init__(); self.setWindowTitle('Audeze Maxwell'); self.setWindowIcon(QIcon.fromTheme('audio-headphones')); self.resize(850,650); self.preferences=QSettings("MaxwellControlCenter", "MaxwellControlCenter")
  self.backend=shutil.which('audezeforlinux') or str(Path.home()/'.local/bin/audezeforlinux'); self.proc=QProcess(self); self.proc.finished.connect(self.done); self.proc.errorOccurred.connect(self.error); self.callback=None; self.temp=tempfile.TemporaryDirectory(); self.curve=None; self.quit_now=False; self.low=False
  self.background_read = False
  self.pending_command = None
  self.headset_online = False
  self.updating_controls = False
  self.edited_controls = set()
  self.status_reader = str(Path(__file__).with_name('read-headset-status.py'))
  root=QVBoxLayout(self); header=QHBoxLayout(); header.setContentsMargins(8,8,8,8); header.setSpacing(14)
  icon=QLabel(); icon.setPixmap(QIcon.fromTheme('audio-headphones').pixmap(48,48)); header.addWidget(icon)
  brand=QVBoxLayout(); brand.setSpacing(2); wordmark=QLabel('A U D E Z E'); wordmark.setStyleSheet('font-size:11px; font-weight:500'); brand.addWidget(wordmark)
  title=QLabel('Maxwell'); title.setStyleSheet('font-size:25px; font-weight:500'); brand.addWidget(title)
  connection=QHBoxLayout(); self.dot=QLabel('●'); self.dot.setStyleSheet('color: gray'); connection.addWidget(self.dot); self.connection=QLabel('Waiting for headset'); connection.addWidget(self.connection); connection.addStretch(); brand.addLayout(connection); header.addLayout(brand,1)
  indicators=QVBoxLayout(); indicators.setSpacing(4); self.battery=QLabel('Battery: Unknown'); self.battery.setStyleSheet('font-size:20px; font-weight:500'); self.battery.setAlignment(Qt.AlignmentFlag.AlignRight); indicators.addWidget(self.battery)
  self.mic=QLabel('Mic: Unknown'); self.mic.setAlignment(Qt.AlignmentFlag.AlignRight); indicators.addWidget(self.mic); self.summary=QLabel('EQ: Unknown'); self.summary.setAlignment(Qt.AlignmentFlag.AlignRight); indicators.addWidget(self.summary); header.addLayout(indicators); root.addLayout(header)
  self.state=QLabel('Ready'); root.addWidget(self.state)
  self.tabs=QTabWidget(); root.addWidget(self.tabs,1)
  audio=self.page('Audio'); group=QGroupBox('Hardware preset'); r=QHBoxLayout(group)
  self.preset = QComboBox()
  self.preset.addItems(PRESETS)
  self.preset.setPlaceholderText('Select a preset')
  self.preset.setCurrentIndex(-1)
  r.addWidget(self.preset, 1)
  self.preset_apply = self.btn(r, 'Apply', self.apply_preset)
  self.preset_apply.setEnabled(False)
  self.preset.currentIndexChanged.connect(lambda index: self.preset_apply.setEnabled(index >= 0))
  audio.addWidget(group)
  self.side_enabled=None; self.side_last=11; self.side_expected=None
  g=QGroupBox('Sidetone'); layout=QVBoxLayout(g); self.side_status=QLabel('Status: Unknown'); layout.addWidget(self.side_status)
  r=QHBoxLayout(); self.side_on=self.btn(r,'On',lambda:self.set_sidetone('on')); self.side_off=self.btn(r,'Off',lambda:self.set_sidetone('off')); layout.addLayout(r)
  r=QHBoxLayout(); self.side=QSlider(Qt.Orientation.Horizontal); self.side.setRange(1,31); self.side.setValue(self.side_last); r.addWidget(self.side,1); self.side_value=QLabel(str(self.side_last)); self.side.valueChanged.connect(lambda v:self.side_value.setText(str(v))); r.addWidget(self.side_value); self.side_apply=self.btn(r,'Apply level',lambda:self.set_sidetone(str(self.side.value()))); layout.addLayout(r); audio.addWidget(g); self.update_side(None)
  noise_group = QGroupBox('Microphone noise suppression')
  noise_layout = QVBoxLayout(noise_group)
  self.noise_current = QLabel('Current mode: Unknown')
  noise_layout.addWidget(self.noise_current)
  noise_row = QHBoxLayout()
  self.noise_mode = QComboBox()
  self.noise_mode.addItems(NOISE_MODES)
  self.noise_mode.setPlaceholderText('Select a mode')
  self.noise_mode.setCurrentIndex(-1)
  self.noise_mode.activated.connect(lambda _: self.edited_controls.add('noise-suppression'))
  noise_row.addWidget(self.noise_mode, 1)
  self.noise_apply = self.btn(noise_row, 'Apply', self.apply_noise_suppression)
  noise_layout.addLayout(noise_row)
  audio.addWidget(noise_group)
  self.noise_mode.setEnabled(False)
  self.noise_apply.setEnabled(False)
  self.noise_expected = None
  self.chat=self.slider(audio,'Game / Chat (0 = Game, 100 = Chat)',100,50,lambda v:['chatmix',str(v)]); self.details=QLabel('Waiting for headset status'); self.details.setWordWrap(True); audio.addWidget(self.details); audio.addWidget(QLabel('Refresh reads hardware values; Apply writes changes.')); audio.addStretch()
  eq=self.page('Equalizer'); r=QHBoxLayout(); self.slot=QComboBox(); self.slot.addItems([f'Custom slot {i}' for i in range(1,5)]); self.slot.currentIndexChanged.connect(self.invalidate); r.addWidget(self.slot); self.btn(r,'Read from headset',self.read_eq); self.btn(r,'Import JSON',self.import_eq); self.btn(r,'Export JSON',self.export_eq); eq.addLayout(r)
  self.bands=[]; r=QHBoxLayout()
  for f in FREQ:
   c=QVBoxLayout(); label=QLabel('0.0 dB'); label.setAlignment(Qt.AlignmentFlag.AlignCenter); c.addWidget(label); s=QSlider(Qt.Orientation.Vertical); s.setRange(-24,24); s.setTickPosition(QSlider.TickPosition.TicksBothSides); s.setTickInterval(6); s.valueChanged.connect(lambda v,l=label:l.setText(f'{v/2:+.1f} dB')); c.addWidget(s,1,Qt.AlignmentFlag.AlignHCenter); l=QLabel(f); l.setAlignment(Qt.AlignmentFlag.AlignCenter); c.addWidget(l); r.addLayout(c); self.bands.append(s)
  eq.addLayout(r,1); r=QHBoxLayout(); self.btn(r,'Flat EQ',lambda:[s.setValue(0) for s in self.bands]); self.save=self.btn(r,'Save to headset',self.save_eq); self.save.setEnabled(False); eq.addLayout(r); self.eqnote=QLabel('Read the selected hardware slot before saving.'); eq.addWidget(self.eqnote)
  mix=self.page('Linux mixer'); self.mixstatus=QLabel('Discovering Maxwell audio devices…'); mix.addWidget(self.mixstatus)
  hardware_row = QHBoxLayout()
  self.max_volume = self.btn(hardware_row, 'Set Game and Chat hardware volume to 100%', self.max_hardware_volume)
  self.max_volume.setToolTip('Sets both Maxwell hardware playback controls (PCM,0 and PCM,1) to 100%, like Game/Chat setup does.')
  self.auto_max_volume = QCheckBox('Also do this when the app starts or the dongle is plugged in')
  self.auto_max_volume.setChecked(self.preferences.value('maxVolumeOnStart', False, type=bool))
  self.auto_max_volume.toggled.connect(self.auto_max_volume_changed)
  hardware_row.addWidget(self.auto_max_volume)
  hardware_row.addStretch()
  mix.addLayout(hardware_row)
  self.dongle_card = None
  self.max_volume_proc = QProcess(self)
  self.max_volume_proc.finished.connect(self.max_volume_done)
  self.max_volume_proc.errorOccurred.connect(lambda e: self.max_volume_done(-1, QProcess.ExitStatus.CrashExit) if e == QProcess.ProcessError.FailedToStart else None)
  self.mixrows=QVBoxLayout(); mix.addLayout(self.mixrows); mix.addStretch(); self.mixer_widgets={}; self.mixer_pending={}; self.mixer_jobs={}
  self.mixproc=QProcess(self); self.mixproc.finished.connect(self.mixer_result); self.mixproc.errorOccurred.connect(lambda e:self.mixstatus.setText(self.mixproc.errorString())); self.mixkind='sinks'; self.mixdata=[]
  self.mixtimer=QTimer(self); self.mixtimer.timeout.connect(self.refresh_nodes); self.mixtimer.start(1500); QTimer.singleShot(0,self.refresh_nodes)
  self.preset.activated.connect(lambda _: self.edited_controls.add('preset'))
  self.side.valueChanged.connect(lambda _: self.mark_edited('sidetone'))
  self.chat.valueChanged.connect(lambda _: self.mark_edited('chatmix'))
  diag=self.page('Device')
  self.btn(diag, 'Refresh status', lambda: self.refresh(background=False))
  self.btn(diag, 'Reconnect dongle', lambda: self.run(['reset-dongle']))

  for name,args in [('Firmware status',['firmware','status']),('Check firmware updates',['firmware','check']),('Run doctor',['doctor']),('List backups',['backup','list'])]: self.btn(diag,name,lambda a=args:self.run(a))
  self.output=QPlainTextEdit(); self.output.setReadOnly(True); diag.addWidget(self.output,1)
  settings=self.page('Settings'); self.live=QCheckBox('Refresh headset status while the window is open'); self.live.setChecked(self.preferences.value('liveStatus', True, type=bool)); settings.addWidget(self.live); self.poll=QCheckBox('Refresh headset status every 60 seconds in the tray'); self.poll.setChecked(self.preferences.value("refresh60", False, type=bool)); settings.addWidget(self.poll); self.traycheck=QCheckBox('Close to system tray'); self.traycheck.setChecked(self.preferences.value("closeToTray", True, type=bool)); settings.addWidget(self.traycheck); settings.addWidget(QLabel('Status reads do not reset the dongle. Use Reconnect dongle in the Device tab if needed.')); settings.addStretch(); settings.addWidget(QLabel(f'Maxwell Control Center {APP_VERSION}'))
  config_home = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)
  self.autostart_file = Path(config_home) / 'autostart' / 'maxwell-control.desktop'
  self.autostart = QCheckBox('Start Maxwell Control Center when I log in')
  self.autostart.setChecked(self.autostart_file.is_file())
  self.autostart.toggled.connect(self.set_autostart)
  settings.insertWidget(0, self.autostart)
  self.poll.toggled.connect(lambda v:self.save_preference("refresh60",v)); self.traycheck.toggled.connect(lambda v:self.save_preference("closeToTray",v))
  self.add_headset_controls()
  self.tabs.setCurrentIndex(max(0,min(self.tabs.count()-1,self.preferences.value("lastTab",0,type=int)))); self.tabs.currentChanged.connect(lambda v:self.save_preference("lastTab",v))
  geometry=self.preferences.value("geometry",QByteArray(),type=QByteArray)
  if not geometry.isEmpty():self.restoreGeometry(geometry)
  QApplication.instance().aboutToQuit.connect(self.save_geometry)
  self.tray=QSystemTrayIcon(QIcon.fromTheme('audio-headphones'),self); menu=QMenu(); menu.addAction('Open Control Center',self.showNormal); menu.addAction('Refresh status',lambda: self.refresh(background=False)); pm=menu.addMenu('EQ preset');
  for i,p in enumerate(PRESETS): pm.addAction(p,lambda checked=False,n=i+1:self.run(['eq','preset',str(n)]))
  menu.addAction('Quit',self.exit_app); self.tray.setContextMenu(menu); self.tray.activated.connect(lambda reason:self.showNormal() if reason==QSystemTrayIcon.ActivationReason.Trigger else None); self.tray.show(); self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.poll_status)
  self.read_timeout = QTimer(self)
  self.read_timeout.setSingleShot(True)
  self.read_timeout.timeout.connect(self.proc.kill)
  self.live.toggled.connect(self.live_changed)
  self.poll.toggled.connect(lambda _: self.schedule_poll())
 def add_headset_controls(self):
  page = self.page('Headset Controls')
  guide = QTextBrowser()
  guide.setOpenExternalLinks(True)
  guide.setHtml("""
   <h2>Maxwell 1 · PlayStation</h2>
   <h3>Power button</h3>
   <ul>
    <li><b>Hold for about 3 seconds</b> to turn the headset on or off.</li>
    <li><b>Press once</b> to play or pause media, or answer or end a call.</li>
    <li><b>Press twice</b> to start Bluetooth pairing.</li>
   </ul>
   <h3>Volume wheel</h3>
   <ul>
    <li><b>Turn</b> to change headphone volume.</li>
    <li><b>Press once, then turn up or down</b> to skip to the next or previous track.</li>
    <li><b>Press twice, then turn</b> to cycle through EQ presets.</li>
   </ul>
   <h3>Game/Chat wheel</h3>
   <ul>
    <li><b>Turn</b> to balance Game and Chat when both outputs are in use.</li>
    <li><b>Press once, then turn</b> to adjust how much of your own mic you hear (sidetone).</li>
    <li><b>Press twice</b> to toggle sidetone on or off.</li>
   </ul>
   <h3>Microphone controls</h3>
   <ul>
    <li><b>Mute switch on the left earcup</b> &nbsp; Up enables the mic. Down mutes it.</li>
    <li><b>AI noise suppression button</b> &nbsp; Press once to cycle Off, Low, and High
        for outgoing mic audio.</li>
   </ul>
   <h3>PlayStation USB dongle</h3>
   <ul>
    <li><b>Mode switch</b> &nbsp; Unplug the dongle before switching. Use PC for Linux
        or a computer, and PS for PlayStation.</li>
    <li><b>Recessed pairing button</b> &nbsp; On firmware v1.0.1.50 or newer, press it
        once with a paper clip. When the dongle LED flashes, press the headset power
        button three times. See Audeze's pairing instructions for older firmware.</li>
   </ul>
   <p><a href="https://www.audeze.com/pages/maxwell-user-guide">Audeze Maxwell user guide</a>
   · <a href="https://support.audeze.com/hc/en-us/articles/15895333418893-Updating-Maxwell-s-Firmware">Dongle pairing instructions</a></p>
  """)
  page.addWidget(guide)

 def page(self,name):
  w=QWidget(); l=QVBoxLayout(w); self.tabs.addTab(w,name); return l
 def btn(self,l,name,fn):
  b=QPushButton(name); b.clicked.connect(lambda checked=False:fn()); l.addWidget(b); return b
 def slider(self,l,name,maxval,default,cmd):
  g=QGroupBox(name); r=QHBoxLayout(g); s=QSlider(Qt.Orientation.Horizontal); s.setRange(0,maxval); s.setValue(default); r.addWidget(s,1); label=QLabel(str(default)); s.valueChanged.connect(lambda v:label.setText(str(v))); r.addWidget(label); self.btn(r,'Apply',lambda:self.run(cmd(s.value()))); l.addWidget(g); return s
 def apply_preset(self):
  index = self.preset.currentIndex()
  if index >= 0:
   self.run(['eq', 'preset', str(index + 1)])

 def update_preset(self, preset):
  index = preset.get('index')
  valid = type(index) is int and 1 <= index <= len(PRESETS)
  if 'preset' not in self.edited_controls:
   self.preset.setCurrentIndex(index - 1 if valid else -1)
  return (preset.get('name') or PRESETS[index - 1]) if valid else 'Unknown'

 def update_side(self,enabled):
  self.side_enabled=enabled
  self.side_status.setText('Status: '+({True:'On',False:'Off'}.get(enabled,'Unknown')))
  self.side_on.setEnabled(enabled is False); self.side_off.setEnabled(enabled is True); self.side_apply.setEnabled(enabled is True); self.side.setEnabled(enabled is not None)
 def set_sidetone(self,value):
  if self.side_enabled is None or (self.proc.state()!=QProcess.ProcessState.NotRunning and (not self.background_read or self.pending_command)):return
  self.run(['sidetone',value])
 def apply_noise_suppression(self):
  mode = self.noise_mode.currentIndex()
  if mode >= 0:
   self.run(['noise-suppression', str(mode)])

 def update_noise_suppression(self, mode):
  name = NOISE_MODES[mode] if mode is not None else 'Unknown'
  self.noise_current.setText(f'Current mode: {name}')
  if mode is None:
   self.edited_controls.discard('noise-suppression')
  if 'noise-suppression' not in self.edited_controls:
   self.noise_mode.setCurrentIndex(-1 if mode is None else mode)
  self.noise_mode.setEnabled(mode is not None)
  self.noise_apply.setEnabled(mode is not None)
  if self.noise_expected is not None:
   if mode != self.noise_expected:
    self.state.setText('Noise suppression change not confirmed by headset')
   self.noise_expected = None

 def mark_edited(self, control):
  if not self.updating_controls:
   self.edited_controls.add(control)

 def showEvent(self, event):
  super().showEvent(event)
  self.timer.start(0)

 def hideEvent(self, event):
  super().hideEvent(event)
  self.schedule_poll()

 def changeEvent(self, event):
  super().changeEvent(event)
  if event.type() == QEvent.Type.WindowStateChange:
   if self.isMinimized():
    self.schedule_poll()
   else:
    self.timer.start(0)

 def live_changed(self, enabled):
  self.save_preference('liveStatus', enabled)
  if enabled:
   self.timer.start(0)
  else:
   self.schedule_poll()

 def schedule_poll(self):
  self.timer.stop()
  if self.isVisible() and not self.isMinimized():
   if self.live.isChecked():
    self.timer.start(5000 if self.headset_online else 15000)
  elif self.poll.isChecked():
   self.timer.start(60000)

 def poll_status(self):
  self.schedule_poll()
  if self.proc.state() == QProcess.ProcessState.NotRunning:
   self.refresh()

 def run(self, args, cb=None, *, read_status=False, background=False):
  if self.proc.state() != QProcess.ProcessState.NotRunning:
   if self.background_read and not background and self.pending_command is None:
    self.pending_command = (args, cb, read_status)
    self.state.setText('Waiting for current status read…')
   elif not background:
    self.state.setText('Busy; retry when finished')
   return
  self.args = args
  self.callback = cb
  self.background_read = background
  if not background:
   self.state.setText('Working…')
   self.output.setPlainText('Reading headset status…' if read_status else '$ audezeforlinux ' + ' '.join(args))
  if args[:1] == ['noise-suppression']:
   self.edited_controls.discard('noise-suppression')
   self.noise_expected = int(args[1])
   self.output.setPlainText(f'Setting noise suppression to {NOISE_MODES[self.noise_expected]}…')
   self.noise_current.setText('Current mode: Updating…')
   self.noise_apply.setEnabled(False)
   self.read_timeout.start(8000)
   self.proc.start(sys.executable, [self.status_reader, self.backend, args[1]])
  elif read_status:
   self.read_timeout.start(8000)
   self.proc.start(sys.executable, [self.status_reader, self.backend])
  else:
   if args[:2] == ['eq', 'preset']:
    self.edited_controls.discard('preset')
   elif args[0] == 'chatmix':
    self.edited_controls.discard('chatmix')
   if args[0] == 'sidetone':
    value = args[1]
    if value in ('on', 'off'):
     self.side_expected = ('enabled', value == 'on')
    else:
     self.edited_controls.discard('sidetone')
     self.side_expected = ('level', int(value))
    self.update_side(None)
    self.side_status.setText('Status: Updating…')
   self.proc.start(self.backend, args)

 def done(self, code, status):
  self.read_timeout.stop()
  out = bytes(self.proc.readAllStandardOutput()).decode(errors='replace')
  err = bytes(self.proc.readAllStandardError()).decode(errors='replace')
  ok = code == 0 and status == QProcess.ExitStatus.NormalExit
  if not self.background_read:
   self.output.appendPlainText(out + '\n' + err)
   self.state.setText('Command completed' if ok else 'Command failed; see Device tab')
  cb, self.callback = self.callback, None
  self.background_read = False
  if cb:
   try:
    cb(out, ok)
   except Exception as exc:
    self.state.setText(str(exc))
  if self.pending_command:
   args, callback, read_status = self.pending_command
   self.pending_command = None
   self.run(args, callback, read_status=read_status)
   return
  if self.args and (self.args[0] in ('sidetone', 'noise-suppression') or (
   ok and (self.args[0] in ('chatmix', 'reset-dongle') or
           self.args[:2] == ['eq', 'preset'] or '--file' in self.args)
  )):
   self.timer.stop()
   QTimer.singleShot(350 if self.args[0] in ('sidetone', 'noise-suppression') else 0, self.refresh)
  else:
   self.schedule_poll()

 def error(self, error):
  if error == QProcess.ProcessError.FailedToStart:
   self.done(-1, QProcess.ExitStatus.CrashExit)

 def refresh(self, *, background=True):
  self.run([], self.telemetry, read_status=True, background=background)

 def telemetry(self,out,ok):
  if not ok:
   self.clear_header('Status unavailable'); return
  try: d=json.loads(out)
  except (ValueError,TypeError): self.clear_header('Invalid status response'); return
  if not d.get('device_responding') or d.get('link')!='ok':
   self.clear_header('Headset not responding'); return
  b=d.get('battery_percent'); mic=d.get('mic_muted'); preset=d.get('preset') or {}; side=d.get('sidetone') or {}; chat=d.get('chat_mix') or {}; fw=d.get('firmware') or {}; noise=d.get('noise_reduction') or {}
  bs=f'{b}%' if type(b) in (int,float) else 'Unknown'; ms={True:'Muted',False:'Active'}.get(mic,'Unknown')
  mode = noise.get('code')
  if type(mode) is not int or not 0 <= mode < len(NOISE_MODES) or 'noise_reduction' in (d.get('unreadable') or ()):
   mode = None
  self.update_noise_suppression(mode)
  self.headset_online = True
  self.updating_controls = True
  ps = self.update_preset({} if 'preset' in (d.get('unreadable') or ()) else preset)
  if 'sidetone' in (d.get('unreadable') or ()):
   side = {}
  level=side.get('level'); mix=chat.get('chat_pct')
  enabled=side.get('enabled'); enabled=enabled if type(enabled) is bool else None
  if 'sidetone' not in self.edited_controls and type(level)==int and 1<=level<=31: self.side_last=level; self.side.setValue(level)
  self.update_side(enabled)
  self.confirm_sidetone(enabled, level)
  if 'chatmix' not in self.edited_controls and type(mix)==int and 0<=mix<=100: self.chat.setValue(mix)
  self.updating_controls = False
  power={True:'USB powered',False:'Battery powered'}.get(d.get('usb_powered'),'Power unknown')
  text=f'Battery: {bs}   |   Mic: {ms}   |   Active EQ: {ps}'; self.summary.setText('EQ: '+ps); self.battery.setText(bs); self.mic.setText('Mic: '+ms); self.dot.setStyleSheet('color: #48a868'); self.connection.setText('Connected · '+d.get('model','Maxwell')); self.tray.setToolTip(text)
  self.details.setText(f"{d.get('model','Unknown model')} — Connected\n{power} | Sidetone: { {True:'On',False:'Off'}.get(side.get('enabled'),'Unknown')}\nHeadset: {fw.get('headset','Unknown')} | Dongle: {fw.get('dongle','Unknown')}" + (' — Firmware mismatch' if fw.get('match') is False else ''))
  if type(b) in (int,float) and 0<=b<=15 and not self.low: self.tray.showMessage('Maxwell battery low',bs); self.low=True
  elif type(b) in (int,float) and b>15: self.low=False
 def confirm_sidetone(self, enabled=None, level=None):
  if self.side_expected is None:
   return
  field, expected = self.side_expected
  self.side_expected = None
  actual = enabled if field == 'enabled' else level
  if type(actual) is not type(expected) or actual != expected:
   self.state.setText('Sidetone change not confirmed by headset; see Device tab')

 def clear_header(self,message):
  self.headset_online = False
  self.update_noise_suppression(None)
  self.update_preset({})
  self.confirm_sidetone()
  self.update_side(None); self.details.setText(message)
  self.dot.setStyleSheet('color: gray'); self.connection.setText(message); self.battery.setText('Battery: Unknown'); self.mic.setText('Mic: Unknown'); self.summary.setText('EQ: Unknown')
 def invalidate(self): self.curve=None; self.save.setEnabled(False); self.eqnote.setText('Read this slot before saving.')
 def gains(self,d):
  if isinstance(d,dict):
   if isinstance(d.get('gain_db'),list) and len(d['gain_db'])==10: return d['gain_db']
   for v in d.values():
    try:return self.gains(v)
    except ValueError:pass
  if isinstance(d,list):
   if len(d)==10 and all(isinstance(v,dict) and 'gain_db' in v for v in d): return [v['gain_db'] for v in d]
  raise ValueError('Unrecognized EQ JSON format; no hardware write enabled.')
 def updated(self,d):
  vals=[s.value()/2 for s in self.bands]
  def walk(x):
   if isinstance(x,dict):
    return {k:(vals if k=='gain_db' and isinstance(v,list) and len(v)==10 else walk(v)) for k,v in x.items()}
   if isinstance(x,list):
    if len(x)==10 and all(isinstance(v,dict) and 'gain_db' in v for v in x):return [dict(v,gain_db=g) for v,g in zip(x,vals)]
    return [walk(v) for v in x]
   return x
  return walk(d)
 def load_curve(self,path,hardware=False):
  d=json.loads(Path(path).read_text()); vals=self.gains(d)
  if not all(type(v) in (int,float) and -12<=v<=12 for v in vals):raise ValueError('Invalid EQ gain values')
  for s,v in zip(self.bands,vals):s.setValue(round(v*2))
  if hardware:self.curve=d; self.save.setEnabled(True); self.eqnote.setText('Slot loaded. Apply changes explicitly to save and activate.')
 def read_eq(self):
  slot=self.slot.currentIndex(); p=Path(self.temp.name)/'read.json'; p.unlink(missing_ok=True)
  self.run(['eq','custom',str(slot+1),'--export',str(p)],lambda o,ok:self.load_curve(p,True) if ok and self.slot.currentIndex()==slot else None)
 def import_eq(self):
  p,_=QFileDialog.getOpenFileName(self,'Import EQ','','JSON (*.json)');
  if p:
   try:self.load_curve(p)
   except Exception as e: self.state.setText(str(e))
 def export_eq(self):
  p,_=QFileDialog.getSaveFileName(self,'Export EQ','maxwell-eq.json','JSON (*.json)');
  if p:Path(p).write_text(json.dumps(self.updated(self.curve) if self.curve else {'gain_db':[s.value()/2 for s in self.bands]},indent=2))
 def save_eq(self):
  if self.curve is None:return
  n=self.slot.currentIndex()+1
  if QMessageBox.question(self,'Save EQ',f'Overwrite and activate custom slot {n}?')!=QMessageBox.StandardButton.Yes:return
  p=Path(self.temp.name)/'write.json'; p.write_text(json.dumps(self.updated(self.curve))); self.run(['eq','custom',str(n),'--file',str(p)])
 def refresh_nodes(self):
  self.check_dongle()
  if self.mixproc.state()!=QProcess.ProcessState.NotRunning:return
  self.mixkind='sinks'; self.mixdata=[]; self.mixproc.start('pactl',['-f','json','list','sinks'])
 def mixer_result(self,code,status):
  raw=bytes(self.mixproc.readAllStandardOutput()); err=bytes(self.mixproc.readAllStandardError()).decode(errors='replace')
  try:
   if code:raise ValueError(err or 'Audio server unavailable')
   data=json.loads(raw)
   for d in data:
    props=d.get('properties') or {}; name=d.get('name',''); desc=d.get('description',''); identity=' '.join([name,desc]+[str(props.get(k,'')) for k in ('device.product.name','device.description','alsa.card_name','device.vendor.name','device.vendor.id')]).lower()
    if 'maxwell' not in identity and 'audeze' not in identity and '3329' not in identity:continue
    if self.mixkind=='sources' and (name.endswith('.monitor') or d.get('monitor_of_sink') not in (None,4294967295,'4294967295','n/a')):continue
    hint=' '.join([name,desc,str(props.get('device.profile.name','')),str(props.get('alsa.name',''))]).lower()
    if self.mixkind=='sources':label='Microphone'
    elif 'usb-Audeze_LLC_Audeze_Maxwell_Dongle' in name and name.endswith('.pro-output-1'):label='Game'
    elif 'usb-Audeze_LLC_Audeze_Maxwell_Dongle' in name and name.endswith('.pro-output-0'):label='Chat'
    elif 'chat' in hint:label='Chat'
    elif 'game' in hint:label='Game'
    elif 'iec958' in hint or 'digital' in hint or 'spdif' in hint:label='Maxwell · Digital output'
    elif 'analog' in hint:label='Maxwell · Analog output'
    else:label='Maxwell · Headphones'
    vols=[v.get('value',0) for v in (d.get('volume') or {}).values() if isinstance(v,dict)]
    if not vols:continue
    self.mixdata.append(((self.mixkind,name),label,desc,round(sum(vols)/len(vols)*100/65536),bool(d.get('mute'))))
   if self.mixkind=='sinks':
    self.mixkind='sources'; self.mixproc.start('pactl',['-f','json','list','sources']); return
   self.render_mixer()
  except Exception as e:self.mixstatus.setText('Mixer unavailable: '+str(e))
 def render_mixer(self):
  order={'Game':0,'Chat':1,'Microphone':2}
  self.mixdata.sort(key=lambda d:(order.get(d[1],3),d[0][1]))
  keys={d[0] for d in self.mixdata}
  if keys and not self.mixer_widgets and not self.headset_online:
   foreground = self.isVisible() and not self.isMinimized()
   if (foreground and self.live.isChecked()) or (not foreground and self.poll.isChecked()):
    self.timer.start(0)
  for key in list(self.mixer_widgets):
   if key not in keys:
    group,*_=self.mixer_widgets.pop(key); group.deleteLater(); self.mixer_pending.pop(key,None)
  for key,label,desc,volume,muted in self.mixdata:
   if key not in self.mixer_widgets:
    group=QGroupBox(label); group.setToolTip(desc+'\n'+key[1]); layout=QHBoxLayout(group); slider=QSlider(Qt.Orientation.Horizontal); slider.setRange(0,100); layout.addWidget(slider,1); value=QLabel(); layout.addWidget(value); mute=QCheckBox('Mute'); layout.addWidget(mute); self.mixrows.addWidget(group); self.mixer_widgets[key]=(group,slider,value,mute)
    slider.valueChanged.connect(lambda v,k=key:self.mixer_volume(k,v)); mute.clicked.connect(lambda checked,k=key:self.mixer_write(k,'mute','1' if checked else '0'))
   group,slider,value,mute=self.mixer_widgets[key]
   group.setTitle(label); group.setToolTip(desc+'\n'+key[1])
   self.mixrows.removeWidget(group); self.mixrows.addWidget(group)
   if key not in self.mixer_pending and key not in self.mixer_jobs and not slider.isSliderDown():
    slider.blockSignals(True); slider.setValue(min(100,volume)); slider.blockSignals(False); value.setText(f'{volume}%'); mute.setChecked(muted)
  labels={d[1] for d in self.mixdata}
  self.mixstatus.setText('Live sync · Game, Chat and Microphone connected' if {'Game','Chat','Microphone'} <= labels else ('Live sync · Some endpoints unavailable; check Pro Audio profile' if keys else 'No Maxwell audio devices detected. Waiting for connection…'))
 def mixer_volume(self,key,value):
  if key not in self.mixer_widgets:return
  self.mixer_widgets[key][2].setText(f'{value}%'); self.mixer_pending[key]=str(value)+'%'
  QTimer.singleShot(120,lambda k=key,v=str(value)+'%':self.flush_volume(k,v))
 def flush_volume(self,key,value):
  if self.mixer_pending.get(key)!=value or key in self.mixer_jobs:return
  self.mixer_pending.pop(key,None); self.mixer_write(key,'volume',value)
 def mixer_write(self,key,kind,value):
  if key not in self.mixer_widgets:return
  if key in self.mixer_jobs:
   if kind=='mute':QTimer.singleShot(150,lambda:self.mixer_write(key,kind,value))
   return
  job=QProcess(self); self.mixer_jobs[key]=job
  def done(*args):
   if self.mixer_jobs.get(key) is not job:return
   self.mixer_jobs.pop(key,None); job.deleteLater()
   if key in self.mixer_pending:self.flush_volume(key,self.mixer_pending[key])
   QTimer.singleShot(200,self.refresh_nodes)
  job.finished.connect(done); job.errorOccurred.connect(done); job.start('pactl',['set-'+('sink' if key[0]=='sinks' else 'source')+'-'+kind,key[1],value])
 def maxwell_alsa_cards(self):
  cards = []
  for id_file in sorted(Path('/proc/asound').glob('card[0-9]*/usbid')):
   try:
    usb_id = id_file.read_text().strip().lower()
   except OSError:
    continue
   if usb_id == MAXWELL_PS_USB_ID:
    cards.append(id_file.parent.name[len('card'):])
  return cards

 def max_hardware_volume(self):
  if self.max_volume_proc.state() != QProcess.ProcessState.NotRunning:
   return
  amixer = shutil.which('amixer')
  if not amixer:
   QMessageBox.warning(self, 'amixer not found', 'Install alsa-utils to provide amixer, then try again.')
   return
  cards = self.maxwell_alsa_cards()
  if len(cards) != 1:
   QMessageBox.warning(self, 'Maxwell dongle not found', f'Connect exactly one Maxwell 1 PlayStation dongle ({MAXWELL_PS_USB_ID}) and try again.')
   return
  answer = QMessageBox.question(self, 'Set hardware volume to 100%',
   'This sets both Maxwell hardware playback controls (Game and Chat) to 100%.\n\n'
   'Lower your headset volume before continuing.\n\nContinue?')
  if answer != QMessageBox.StandardButton.Yes:
   return
  self.apply_max_volume(amixer, cards[0])

 def auto_max_volume_changed(self, enabled):
  if enabled:
   answer = QMessageBox.question(self, 'Set hardware volume automatically',
    'Maxwell Control Center will set both hardware playback controls (Game and Chat) to 100% '
    'without asking, each time it starts and each time the dongle is plugged in.\n\n'
    'Keep your headset volume low when you connect it.\n\nTurn this on?')
   if answer != QMessageBox.StandardButton.Yes:
    self.auto_max_volume.blockSignals(True)
    self.auto_max_volume.setChecked(False)
    self.auto_max_volume.blockSignals(False)
    return
  self.save_preference('maxVolumeOnStart', enabled)

 def check_dongle(self):
  cards = self.maxwell_alsa_cards()
  card = cards[0] if len(cards) == 1 else None
  if card == self.dongle_card:
   return
  self.dongle_card = card
  if card is not None and self.auto_max_volume.isChecked():
   # Give udev and the audio server a moment to finish restoring saved levels first.
   QTimer.singleShot(3000, lambda: self.auto_apply_max_volume(card))

 def auto_apply_max_volume(self, card):
  if self.dongle_card != card or not self.auto_max_volume.isChecked():
   return
  if self.max_volume_proc.state() != QProcess.ProcessState.NotRunning:
   QTimer.singleShot(1000, lambda: self.auto_apply_max_volume(card))
   return
  amixer = shutil.which('amixer')
  if not amixer:
   self.state.setText('Could not set hardware volume: install alsa-utils to provide amixer.')
   return
  self.apply_max_volume(amixer, card)

 def apply_max_volume(self, amixer, card):
  self.max_volume.setEnabled(False)
  self.state.setText('Setting Maxwell hardware playback controls to 100%…')
  self.max_volume_proc.start(amixer, ['-c', card, '-s'])
  self.max_volume_proc.write(b'sset PCM,0 100%\nsset PCM,1 100%\n')
  self.max_volume_proc.closeWriteChannel()

 def max_volume_done(self, code, status):
  self.max_volume.setEnabled(True)
  if code == 0 and status == QProcess.ExitStatus.NormalExit:
   self.state.setText('Both Maxwell hardware playback controls are set to 100%.')
  else:
   err = bytes(self.max_volume_proc.readAllStandardError()).decode(errors='replace').strip()
   self.state.setText('Could not set hardware volume: ' + (err or self.max_volume_proc.errorString()))
  QTimer.singleShot(200, self.refresh_nodes)

 def set_autostart(self, enabled):
  try:
   if not enabled:
    self.autostart_file.unlink(missing_ok=True)
    return

   launcher = Path.home() / '.local/bin/maxwell-control'
   if not launcher.is_file() or not os.access(launcher, os.X_OK):
    raise OSError('Run the Maxwell installer first so the login entry can use the installed launcher.')
   desktop_file = Path.home() / '.local/share/applications/maxwell-control.desktop'
   entry = b'\n'.join(
    line + b' --start-in-tray' if line.startswith(b'Exec=') else line
    for line in desktop_file.read_bytes().split(b'\n')
   )
   self.autostart_file.parent.mkdir(parents=True, exist_ok=True)
   output = QSaveFile(str(self.autostart_file))
   if not output.open(QIODevice.OpenModeFlag.WriteOnly):
    raise OSError(output.errorString())
   if output.write(entry) != len(entry):
    output.cancelWriting()
    raise OSError(output.errorString())
   if not output.commit():
    raise OSError(output.errorString())
  except OSError as exc:
   self.autostart.blockSignals(True)
   self.autostart.setChecked(self.autostart_file.is_file())
   self.autostart.blockSignals(False)
   QMessageBox.warning(self, 'Could not change login startup', str(exc))

 def save_preference(self,key,value):
  self.preferences.setValue(key,value); self.preferences.sync()
 def save_geometry(self):
  self.save_preference("geometry",self.saveGeometry())
 def closeEvent(self,e):
  self.save_geometry()
  if not self.quit_now and self.traycheck.isChecked() and QSystemTrayIcon.isSystemTrayAvailable():e.ignore();self.hide()
  else:self.tray.hide();e.accept();QApplication.quit()
 def exit_app(self):self.quit_now=True;self.close()
if __name__=='__main__':
 if '--version' in sys.argv[1:]:
  print(f'Maxwell Control Center {APP_VERSION}')
  sys.exit(0)
 start_in_tray = '--start-in-tray' in sys.argv[1:]
 app = QApplication([arg for arg in sys.argv if arg != '--start-in-tray'])
 w = Window()
 if start_in_tray and QSystemTrayIcon.isSystemTrayAvailable():
  w.schedule_poll()
 else:
  w.show()
 sys.exit(app.exec())
