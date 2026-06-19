#!/usr/bin/env python3
from __future__ import annotations

import unittest

from evdev import ecodes as e

from client import KeyDecoder
from settings import exit_sequences, normalize_exit_chord


class KeyDecoderTests(unittest.TestCase):
    def decode(self, value):
        decoder = KeyDecoder()
        return decoder.feed(value)

    def test_lowercase_key(self):
        events, should_exit = self.decode(b"a")
        self.assertFalse(should_exit)
        self.assertEqual(events, [(e.KEY_A, 1), (e.KEY_A, 0)])

    def test_uppercase_uses_shift(self):
        events, _ = self.decode(b"A")
        self.assertEqual(events, [
            (e.KEY_LEFTSHIFT, 1), (e.KEY_A, 1), (e.KEY_A, 0), (e.KEY_LEFTSHIFT, 0),
        ])

    def test_shifted_symbol(self):
        events, _ = self.decode(b"?")
        self.assertEqual(events, [
            (e.KEY_LEFTSHIFT, 1), (e.KEY_SLASH, 1), (e.KEY_SLASH, 0), (e.KEY_LEFTSHIFT, 0),
        ])

    def test_arrow_sequence(self):
        events, _ = self.decode(b"\x1b[A")
        self.assertEqual(events, [(e.KEY_UP, 1), (e.KEY_UP, 0)])

    def test_ctrl_key(self):
        events, _ = self.decode(b"\x03")
        self.assertEqual(events, [
            (e.KEY_LEFTCTRL, 1), (e.KEY_C, 1), (e.KEY_C, 0), (e.KEY_LEFTCTRL, 0),
        ])

    def test_exit_sequence_while_ctrl_is_held(self):
        events, should_exit = self.decode(b"\x17\x05")
        self.assertEqual(events, [])
        self.assertTrue(should_exit)

    def test_exit_sequence_when_ctrl_is_released_before_e(self):
        events, should_exit = self.decode(b"\x17e")
        self.assertEqual(events, [])
        self.assertTrue(should_exit)

    def test_partial_exit_chord_waits_and_then_flushes(self):
        decoder = KeyDecoder()
        events, should_exit = decoder.feed(b"\x17")
        self.assertEqual(events, [])
        self.assertFalse(should_exit)
        self.assertEqual(decoder.pending_timeout(), 0.8)
        self.assertEqual(decoder.flush_pending(), [
            (e.KEY_LEFTCTRL, 1), (e.KEY_W, 1), (e.KEY_W, 0), (e.KEY_LEFTCTRL, 0),
        ])

    def test_custom_chord(self):
        decoder = KeyDecoder("ctrl+q+x")
        events, should_exit = decoder.feed(b"\x11\x18")
        self.assertEqual(events, [])
        self.assertTrue(should_exit)

    def test_chord_validation(self):
        self.assertEqual(normalize_exit_chord("CTRL + W + E"), "ctrl+w+e")
        self.assertIn(b"\x17\x05", exit_sequences("ctrl+w+e"))

    def test_escape_waits_then_flushes(self):
        decoder = KeyDecoder()
        events, should_exit = decoder.feed(b"\x1b")
        self.assertEqual(events, [])
        self.assertFalse(should_exit)
        self.assertEqual(decoder.flush_pending(), [(e.KEY_ESC, 1), (e.KEY_ESC, 0)])


if __name__ == "__main__":
    unittest.main()
