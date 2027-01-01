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
                           ('connector',loan.Path('/tmp')),('run',''),('settle',None),('selected',True)]:
            obj = patch.object(loan,name,return_value=value)
            setattr(self,name+'_mock',obj.start())
            self.addCleanup(obj.stop)

    def writes(self):
        return [c.args for c in self.run_mock.call_args_list if c.args[0]!='journalctl']

    def test_borrow(self):
        self.settle_mock.side_effect = lambda *_: self.out[loan.HDMI].update(enabled=True)
        loan.switch(loan.HDMI)
        self.assertEqual(self.writes(),[
            ('kscreen-doctor','output.HDMI-A-1.enable','output.HDMI-A-1.mode.1',
             'output.HDMI-A-1.position.2259,0'),
            ('ddcutil','setvcp','60','0x05','--bus','13','--noverify')])

    def test_return(self):
        self.out[loan.HDMI]['enabled'] = True
        self.bus_mock.return_value = '4'
        loan.switch(loan.DP)
        self.assertEqual(self.writes(),[('ddcutil','setvcp','60','0x08','--bus','4','--noverify'),
                                       ('kscreen-doctor','output.HDMI-A-1.disable')])

    def test_failed_return_keeps_hdmi(self):
        self.out[loan.HDMI]['enabled'] = True
        self.selected_mock.side_effect = [True,True,False]
        with self.assertRaises(RuntimeError):
            loan.switch(loan.DP)
        self.assertEqual(len(self.writes()),1)

    def test_abort_before_source_switch(self):
        self.settle_mock.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            loan.switch(loan.HDMI)
        self.assertEqual(len(self.writes()),1)

    def test_guard(self):
        for message in ['Pageflip timed out','dsc2_enable','REG_WAIT timeout','lttpr_caps phy_repeater_cnt '*2]:
            self.run_mock.return_value = message
            with self.assertRaises(RuntimeError):
                loan.switch(loan.HDMI)
            self.assertFalse(self.writes())
