import os
import socket
import subprocess
import unittest
from unittest.mock import Mock, patch

import loan


class Loan(unittest.TestCase):
    def test_virtual_only(self):
        self.assertEqual(loan.virtual_node([(17,{'source_type':4})]),17)
        for bad in ([],[(1,{})],[(1,{'source_type':1})],[(1,{'source_type':2})],
                    [(1,{'source_type':4}),(2,{'source_type':4})]):
            with self.assertRaises(ValueError):
                loan.virtual_node(bad)

    def test_peer_credentials(self):
        a,b = socket.socketpair()
        with a,b,patch('pwd.getpwnam') as lookup:
            lookup.return_value.pw_uid = os.getuid()+1
            with self.assertRaises(PermissionError):
                loan.verify(a,'Ruby')
            lookup.return_value.pw_uid = os.getuid()
            loan.verify(a,'Ruby')

    def test_local_roles(self):
        for account,seat,side in [('robin','seat0','borrow'),('Ruby','seat1','offer'),
                                  ('Ruby','seat0',None),('robin','',None)]:
            with patch.dict(os.environ,XDG_SEAT=seat),patch('pwd.getpwuid') as lookup:
                lookup.return_value.pw_name = account
                self.assertEqual(loan.role(),side)

    def test_controls(self):
        for side,wrong in [('offer','borrow'),('borrow','offer')]:
            run = Mock(return_value='active')
            with patch.object(loan,'role',return_value=side):
                with self.assertRaises(ValueError):
                    loan.manage(run,wrong)
                run.assert_not_called()
                self.assertTrue(loan.manage(run,side)['running'])
                self.assertEqual(run.call_args_list[0].args[0],'systemd-run')
                run.reset_mock()
                loan.manage(run,'return')
                self.assertEqual(run.call_args_list[0].args,('systemctl','--user','stop',loan.UNIT))

    def test_local_video(self):
        # Exercise both sides without connecting to either desktop.
        video = ['gst-launch-1.0','-q']
        src = video+['videotestsrc','num-buffers=3']+loan.sender(0,0)[3:]
        sink = video+loan.viewer()[:-3]+['fakesink','sync=false']
        a,b = socket.socketpair()
        with a,b,subprocess.Popen(sink,stdin=b) as viewer:
            b.close()
            try:
                subprocess.run(src,stdout=a,check=True,timeout=8)
                a.close()
                self.assertEqual(viewer.wait(timeout=4),0)
            finally:
                if viewer.poll() is None:
                    viewer.kill()
