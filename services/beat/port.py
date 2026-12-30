"""BeatPort adapter, in-process (ADR-0018 §2): each method calls the function it is named after.

Generated: python tools/arch/gen_port.py beat Beat services.beat.beat:add_file:beat_add_file services.beat.beat:add_link:beat_add_link services.beat.beat:add_take:beat_add_take services.beat.beat:delete:beat_delete services.beat.beat:delete_take:beat_delete_take services.beat.beat:history:beat_history services.beat.beat:item:beat_item services.beat.beat:items:beat_items services.beat.beat:lyrics:beat_lyrics services.beat.beat:lyrics_text:beat_lyrics_text services.beat.beat:save_lyrics:beat_save_lyrics services.beat.beat:set_pitch_scored:beat_set_pitch_scored services.beat.beat:set_singer:beat_set_singer services.beat.beat:status:beat_status services.beat.beat:takes:beat_takes services.beat.beat:to_library:beat_to_library services.beat.lyrics:to_lrc:lyrics_to_lrc services.beat.beat:choose_version:beat_choose_version services.beat.lyrics:align:lyrics_align services.beat.lyrics:group:lyrics_group
Module attributes are looked up at call time, so a test that patches the function still applies."""

from __future__ import annotations

from services.beat import beat as _beat
from services.beat import lyrics as _lyrics


class BeatAdapter:
    def beat_add_file(self, name, data):
        return _beat.add_file(name, data)

    def beat_add_link(self, link):
        return _beat.add_link(link)

    def beat_add_take(self, bid, name, data, start_s=0.0, singer=''):
        return _beat.add_take(bid, name, data, start_s, singer)

    def beat_delete(self, bid):
        return _beat.delete(bid)

    def beat_delete_take(self, bid, n):
        return _beat.delete_take(bid, n)

    def beat_history(self, day_from='', day_to='', singer=''):
        return _beat.history(day_from, day_to, singer)

    def beat_item(self, d):
        return _beat.item(d)

    def beat_items(self):
        return _beat.items()

    def beat_lyrics(self, d):
        return _beat.lyrics(d)

    def beat_lyrics_text(self, d):
        return _beat.lyrics_text(d)

    def beat_save_lyrics(self, bid, lrc=None, text=None, offset_s=None):
        return _beat.save_lyrics(bid, lrc, text, offset_s)

    def beat_set_pitch_scored(self, bid, on):
        return _beat.set_pitch_scored(bid, on)

    def beat_set_singer(self, bid, n, singer):
        return _beat.set_singer(bid, n, singer)

    def beat_status(self):
        return _beat.status()

    def beat_takes(self, d):
        return _beat.takes(d)

    def beat_to_library(self, bid, note=''):
        return _beat.to_library(bid, note)

    def lyrics_to_lrc(self, lines, title=''):
        return _lyrics.to_lrc(lines, title)

    def beat_choose_version(self, bid, key):
        return _beat.choose_version(bid, key)

    def lyrics_align(self, lines, heard):
        return _lyrics.align(lines, heard)

    def lyrics_group(self, heard, pause=None):
        return _lyrics.group(heard, pause)
