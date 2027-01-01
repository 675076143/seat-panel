import unittest
from unittest.mock import patch
import loan
import devices


class Physical(unittest.TestCase):
    def test_merge(self):
        for on in (True,False):
            rows = [dict(kind='screen',original='27M2V-D',seat='seat1',key='card0-DP-3',active=True,status='使用中'),
                    dict(kind='screen',original='27M2V-D',seat='seat0',key='card1-HDMI-A-1',active=on)]
            devices.merge_ioc(rows)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['seat'],'seat0' if on else 'seat1')

    def setUp(self):
        self.out = {'DP-1':dict(enabled=True,pos=dict(x=0,y=0),rotation=1,size=dict(width=3840),scale=1.7),
                    loan.HDMI:dict(enabled=False,connected=True,modes=[
                        dict(id='1',size=dict(width=3840,height=2160),refreshRate=60)])}
        for name,value in [('outputs',self.out),('read','enabled'),('bus','13'),
                           ('connector',loan.Path('/tmp')),('run',''),('wait_quiet',None),('checkpoint',None),('selected',True)]:
            obj = patch.object(loan,name,return_value=value)
            setattr(self,name+'_mock',obj.start())
            self.addCleanup(obj.stop)

    def writes(self):
        return [c.args for c in self.run_mock.call_args_list if c.args[0]!='journalctl']

    def test_borrow(self):
        self.checkpoint_mock.side_effect = lambda *_: self.out[loan.HDMI].update(enabled=True)
        loan.switch(loan.HDMI,None)
        self.assertEqual(self.writes(),[
            ('kscreen-doctor','output.HDMI-A-1.enable','output.HDMI-A-1.mode.1',
             'output.HDMI-A-1.position.2259,0'),
            ('ddcutil','setvcp','60','0x05','--bus','13','--noverify')])

    def test_return(self):
        self.out[loan.HDMI]['enabled'] = True
        self.bus_mock.return_value = '4'
        loan.switch(loan.DP,None)
        self.assertEqual(self.writes(),[('ddcutil','setvcp','60','0x08','--bus','4','--noverify'),
                                       ('kscreen-doctor','output.HDMI-A-1.disable')])

    def test_failed_return_keeps_hdmi(self):
        self.out[loan.HDMI]['enabled'] = True
        self.selected_mock.side_effect = [True,True,False]
        with self.assertRaises(RuntimeError):
            loan.switch(loan.DP,None)
        self.assertEqual(len(self.writes()),1)

    def test_abort_before_source_switch(self):
        self.checkpoint_mock.side_effect = [None,RuntimeError()]
        with self.assertRaises(RuntimeError):
            loan.switch(loan.HDMI,None)
        self.assertEqual(len(self.writes()),1)

    def test_guard(self):
        for message in ['Pageflip timed out','dsc2_enable','REG_WAIT timeout','lttpr_caps phy_repeater_cnt '*2]:
            self.run_mock.return_value = message
            with self.assertRaises(RuntimeError):
                loan.switch(loan.HDMI,None)
            self.assertFalse(self.writes())

    def test_return_lost_dp(self):
        self.out[loan.HDMI]['enabled'] = True
        self.selected_mock.side_effect = [True,True,True,False]
        with self.assertRaisesRegex(RuntimeError,'保留 HDMI'):
            loan.switch(loan.DP,None)
        self.assertEqual(len(self.writes()),1)


class Protection(unittest.TestCase):
    def test_busy(self):
        import management
        with loan.display_lock(), patch.object(management,'trial') as trial:
            with self.assertRaisesRegex(RuntimeError,'正在进行'):
                management.perform('display','mode','DP-1','1')
            trial.assert_not_called()

    @patch('loan.time.monotonic',side_effect=[0,0,5.8,5.8,8])
    @patch('loan.select.select',side_effect=[([1],[],[]),([],[],[])])
    @patch('loan.drm_event',return_value=True)
    def test_late_event_extends_wait(self,event,poll,clock):
        loan.wait_quiet(None,6)
        self.assertEqual(poll.call_args.args[-1],2)

    @patch('loan.time.monotonic',side_effect=[0,0,14,15])
    @patch('loan.select.select',return_value=([1],[],[]))
    @patch('loan.drm_event',return_value=True)
    def test_storm(self,*_):
        with self.assertRaisesRegex(RuntimeError,'持续变化'):
            loan.wait_quiet(None,6)

    @patch('loan.check_layout')
    @patch('loan.run',return_value='')
    @patch('loan.select.select',return_value=([1],[],[]))
    @patch('loan.drm_event',return_value=True)
    def test_event_during_check(self,*_):
        with self.assertRaisesRegex(RuntimeError,'检查期间'):
            loan.checkpoint(None,0,True,{})

    @patch('loan.read',side_effect=['shared','enabled','enabled'])
    @patch('loan.connector',return_value=loan.Path('/tmp'))
    @patch('loan.outputs',return_value={'DP-1':dict(scale=1),loan.HDMI:dict(connected=True,enabled=True)})
    def test_main_changed(self,*_):
        with self.assertRaisesRegex(RuntimeError,'布局'):
            loan.check_layout(True,dict(scale=1.7))

    @patch('loan.socket.socket')
    @patch('loan.run',return_value='{}')
    @patch('loan.switch',side_effect=TimeoutError())
    def test_circuit_breaker(self,switch,*_):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            marker = loan.Path(folder)/'until'
            with self.assertRaisesRegex(RuntimeError,'60 秒'):
                loan.protected_switch(loan.HDMI,marker)
            with self.assertRaisesRegex(RuntimeError,'冷却'):
                loan.protected_switch(loan.DP,marker)
            switch.assert_called_once()

    @patch('loan.run',return_value='-- No entries --')
    @patch('loan.switch')
    def test_missing_kernel_log(self,switch,run):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,'内核日志'):
                loan.protected_switch(loan.DP,loan.Path(folder)/'until')
            switch.assert_not_called()

    @patch('loan.run',side_effect=['','Pageflip timed out'])
    @patch('loan.check_layout')
    def test_fault_during_layout_check(self,*_):
        with self.assertRaisesRegex(RuntimeError,'驱动超时'):
            loan.checkpoint(None,0,True,{})
