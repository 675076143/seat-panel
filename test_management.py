import unittest
from unittest.mock import patch, call
import management as m


class Management(unittest.TestCase):
    @patch.object(m,'run')
    @patch.object(m,'audio',return_value=dict(outputs=[dict(key='usb')], streams=[dict(key='8')]))
    def test_scoped_audio(self, audio, run):
        for action,key,value in [('mute','usb','1'),('volume','usb','62'),
                                 ('default','usb',''),('route','8','usb')]:
            m.audio_action(action,key,value)
        self.assertEqual(run.call_args_list,[
            call('pactl','set-sink-mute','usb','1'),call('pactl','set-sink-volume','usb','62%'),
            call('pactl','set-default-sink','usb'),call('pactl','move-sink-input','8','usb')])
        for action,key,value in [('mute','old','1'),('volume','usb','120'),('route','3','usb')]:
            with self.assertRaises(ValueError):
                m.audio_action(action,key,value)
        self.assertEqual(run.call_count,4)

    def screen(self, current, enabled=True):
        return dict(outputs=[dict(key='DP-1',current=current,enabled=enabled,
                                  modes=[dict(key='1'),dict(key='2')])])

    @patch.object(m,'set_mode')
    @patch.object(m,'displays')
    def test_timeout_and_keep(self, displays, apply):
        for keep in (False,True):
            apply.reset_mock()
            displays.side_effect=[self.screen('1'),self.screen('2')]
            m.trial('DP-1','2',lambda:keep)
            self.assertEqual(apply.call_args_list,[call('DP-1','2')]+([] if keep else [call('DP-1','1')]))

    @patch.object(m,'set_mode')
    @patch.object(m,'displays')
    def test_changed_screen(self, displays, apply):
        displays.side_effect=[self.screen('1',False),self.screen('1'),self.screen('1'),self.screen('1')]
        for mode in ('2','99'):
            with self.assertRaises(ValueError):
                m.trial('DP-1',mode,lambda:True)
        apply.assert_not_called()
        with self.assertRaises(RuntimeError):
            m.trial('DP-1','2',lambda:True)
        self.assertEqual(apply.call_args_list,[call('DP-1','2'),call('DP-1','1')])

    @patch.object(m,'run')
    @patch.object(m,'session_info',return_value=dict(rows=[dict(key='c3',local=False,locked=False)]))
    def test_no_cross_seat_lock(self, info, run):
        with self.assertRaises(ValueError):
            m.sessions('lock','c3')
        run.assert_not_called()

    @patch.object(m,'run')
    def test_no_arbitrary_service(self, run):
        for key in ('other.service','steam-seat-auto-share.timer','--system'):
            with self.assertRaises(ValueError):
                m.diagnostics('start',key)
        run.assert_not_called()

    @patch.object(m,'run')
    @patch.object(m,"driver_checks",return_value=[])
    @patch.object(m,'displays',return_value=dict(outputs=[]))
    @patch.object(m,'audio',return_value=dict(outputs=[{}]))
    def test_diagnostics(self,audio,displays,checks,run):
        def answer(*cmd):
            if '--failed' in cmd:
                return 'example.service loaded failed failed example\napp-steam@11.service loaded failed\napp-steam@22.service loaded failed'
            if cmd[0]=='journalctl':
                return 'example issue'
            return 'ActiveState=active\nLoadState=loaded'
        run.side_effect=answer
        result=m.diagnostics('logs','example.service')
        self.assertEqual([r['reason'] for r in result['rows'] if r['title']=='example.service'],['example issue'])
        self.assertEqual([r['status'] for r in result['rows'] if r['title']=='Steam 启动记录'],['2 条历史失败'])
        self.assertTrue(any(r['title']=='显示输出' and not r['ok'] for r in result['rows']))
        self.assertFalse(any('start' in c.args for c in run.call_args_list))


class DriverChecks(unittest.TestCase):
    def test_driver_states(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as work:
            root = Path(work)
            release = '7.4.0-6-cachyos'
            (root/'usr/lib/modules'/release).mkdir(parents=True)
            def check():
                return m.driver_checks(root,release)[0]['status']
            self.assertEqual(check(), '缺少驱动')
            copy = root/'var/lib/dkms/xpad-beitong/1.4'/release/'x86_64/module/xpad.ko.zst'
            copy.parent.mkdir(parents=True)
            copy.touch()
            with patch.object(m,'run',side_effect=lambda *a,**kw: '/updates/dkms/xpad.ko' if '-n' in a else 'ABC'):
                self.assertEqual(check(), '已就绪')
                loaded = root/'sys/module/xpad/srcversion'
                loaded.parent.mkdir(parents=True)
                loaded.write_text('ABC')
                self.assertEqual(check(), '已加载')
                loaded.write_text('XYZ')
                self.assertEqual(check(), '运行版本不符')
                for other in ['7.4.2-1-cachyos','7.4.0-rc7-1-cachyos-rc']:
                    image = root/'usr/lib/modules'/other/'vmlinuz'
                    image.parent.mkdir(parents=True)
                    image.touch()
                rows = m.driver_checks(root,release)
                self.assertEqual(len(rows),2)
                self.assertIn('7.4.2-1-cachyos',rows[1]['reason'])
            with patch.object(m,'run',side_effect=['/kernel/xpad.ko','XYZ']):
                self.assertEqual(check(), '驱动未生效')
            with patch.object(m,'run',side_effect=RuntimeError):
                self.assertEqual(check(), '无法核验')
