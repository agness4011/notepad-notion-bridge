import unittest
from unittest.mock import MagicMock,patch
from windows_capture import WinCopy, CaptureError, ClipboardBackupError, keystroke

class CaptureTests(unittest.TestCase):
 def machine(self,ownerpid=123):
    m=WinCopy.__new__(WinCopy)
    m.u=MagicMock()
    m.u.GetForegroundWindow.return_value=11
    m.u.GetAsyncKeyState.return_value=0
    m.u.GetClipboardSequenceNumber.side_effect=[10,11]
    m.u.GetClipboardOwner.return_value=12
    m.u.IsClipboardFormatAvailable.return_value=1
    m.pid=MagicMock(side_effect=lambda handle:123 if handle==11 else ownerpid)
    m.backup=MagicMock(return_value=({13:b'old'},10))
    m.chord=MagicMock()
    m.open=MagicMock()
    m.bytes_of=MagicMock(return_value=("안녕하세요😀\r\n메모\x00").encode("utf-16-le"))
    m.restore_locked=MagicMock()
    return m
 def test_ctrl_c_chord(self):
    e=keystroke(0x43)
    self.assertEqual([(x.u.ki.wVk,x.u.ki.dwFlags) for x in e],[(0x11,0),(0x43,0),(0x43,2),(0x11,2)])
 def test_selected_text(self):
    m=self.machine()
    self.assertEqual(m.capture(11,"selection"),"안녕하세요😀\n메모")
    m.chord.assert_called_once_with(11,0x43)
    m.restore_locked.assert_called_once_with({13:b'old'})
    m.u.CloseClipboard.assert_called_once()
 def test_active_document(self):
    m=self.machine()
    with patch("windows_capture.time.sleep"): self.assertEqual(m.capture(11,"document"),"안녕하세요😀\n메모")
    self.assertEqual([x.args for x in m.chord.call_args_list],[(11,0x41),(11,0x43)])
 def test_other_clipboard_owner(self):
    m=self.machine(999)
    with self.assertRaises(CaptureError):m.capture(11,"selection")
    m.bytes_of.assert_not_called()
    m.restore_locked.assert_not_called()
 def test_focus_changed_before_send(self):
    m=self.machine()
    m.u.GetForegroundWindow.return_value=999
    with self.assertRaises(CaptureError):m.capture(11,"selection")
    m.chord.assert_not_called()
    m.backup.assert_not_called()
 def test_complex_clipboard_not_overwritten(self):
    m=self.machine()
    m.backup.side_effect=ClipboardBackupError("unsupported")
    with self.assertRaises(ClipboardBackupError):m.capture(11,"selection")
    m.chord.assert_not_called()
 def test_explicit_one_time_overwrite(self):
    m=self.machine()
    m.backup.side_effect=ClipboardBackupError("unsupported")
    m.u.GetClipboardSequenceNumber.side_effect=[10,10,11]
    self.assertEqual(m.capture(11,"selection",True),"안녕하세요😀\n메모")
    m.restore_locked.assert_not_called()
 def test_empty_selection(self):
    m=self.machine()
    m.bytes_of.return_value=b'\x00\x00'
    with self.assertRaises(CaptureError):m.capture(11,"selection")
    m.restore_locked.assert_called_once()
if __name__=="__main__": unittest.main()
