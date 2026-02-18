"""Tests for audio.py - Audio playback support."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from clanki.audio import (
    AUDIO_ICON,
    AudioPlaceholder,
    _check_audio_available,
    get_audio_unavailable_message,
    is_audio_playback_available,
    parse_audio_placeholders,
    play_audio_by_index,
    play_audio_files,
    play_audio_for_side,
    reset_audio_cache,
    resolve_audio_files,
    substitute_audio_icons,
)


def setup_function():
    """Reset cache before each test."""
    reset_audio_cache()


def teardown_function():
    """Reset cache after each test."""
    reset_audio_cache()


class TestParseAudioPlaceholders:
    """Tests for parse_audio_placeholders function."""

    def test_empty_string(self):
        """Empty string should return empty list."""
        result = parse_audio_placeholders("")
        assert result == []

    def test_no_placeholders(self):
        """Text without placeholders should return empty list."""
        result = parse_audio_placeholders("Hello world, no audio here.")
        assert result == []

    def test_single_index_placeholder(self):
        """Single index placeholder should be found."""
        result = parse_audio_placeholders("Here is [audio: 0] the sound.")
        assert len(result) == 1
        assert result[0].value == "0"
        assert result[0].is_index is True
        assert result[0].index == 0

    def test_single_filename_placeholder(self):
        """Single filename placeholder should be found."""
        result = parse_audio_placeholders("Here is [audio: sound.mp3] the sound.")
        assert len(result) == 1
        assert result[0].value == "sound.mp3"
        assert result[0].is_index is False
        assert result[0].index is None

    def test_multiple_placeholders(self):
        """Multiple placeholders should all be found."""
        text = "[audio: 0] text [audio: word.mp3]"
        result = parse_audio_placeholders(text)
        assert len(result) == 2
        assert result[0].value == "0"
        assert result[1].value == "word.mp3"

    def test_placeholder_with_spaces(self):
        """Placeholder with extra spaces should be parsed."""
        result = parse_audio_placeholders("[audio:   spacy.mp3  ]")
        assert len(result) == 1
        assert result[0].value == "spacy.mp3"

    def test_positions_are_correct(self):
        """Placeholder positions should match the text."""
        text = "before [audio: test.mp3] after"
        result = parse_audio_placeholders(text)
        assert len(result) == 1
        assert text[result[0].start : result[0].end] == "[audio: test.mp3]"


class TestSubstituteAudioIcons:
    """Tests for substitute_audio_icons function."""

    def test_no_placeholders(self):
        """Text without placeholders should be unchanged."""
        text = "Hello world"
        result = substitute_audio_icons(text)
        assert result == text

    def test_single_placeholder(self):
        """Single placeholder should show key to press."""
        text = "Here is [audio: sound.mp3] the sound."
        result = substitute_audio_icons(text)
        # First audio maps to key 5
        assert result == f"Here is {AUDIO_ICON}[5] the sound."

    def test_multiple_placeholders(self):
        """Multiple placeholders should show sequential keys 5-9."""
        text = "[audio: 0] and [audio: 1] and [audio: word.mp3]"
        result = substitute_audio_icons(text)
        # Keys 5, 6, 7 for audio 1, 2, 3
        assert result == f"{AUDIO_ICON}[5] and {AUDIO_ICON}[6] and {AUDIO_ICON}[7]"

    def test_more_than_five_placeholders(self):
        """Audio beyond 5 should show plain icon (no key binding)."""
        text = "[audio: 1] [audio: 2] [audio: 3] [audio: 4] [audio: 5] [audio: 6]"
        result = substitute_audio_icons(text)
        # First 5 have keys 5-9, 6th has no key
        assert result == f"{AUDIO_ICON}[5] {AUDIO_ICON}[6] {AUDIO_ICON}[7] {AUDIO_ICON}[8] {AUDIO_ICON}[9] {AUDIO_ICON}"

    def test_icon_value(self):
        """AUDIO_ICON should be a speaker emoji."""
        assert AUDIO_ICON == "🔊"


class TestResolveAudioFiles:
    """Tests for resolve_audio_files function."""

    def test_no_media_dir(self):
        """Without media dir, should return empty list."""
        result = resolve_audio_files("[audio: 0]", ["sound.mp3"], None)
        assert result == []

    def test_no_placeholders(self):
        """Text without placeholders should return empty list."""
        with patch("pathlib.Path.exists", return_value=True):
            result = resolve_audio_files("Hello", ["sound.mp3"], Path("/media"))
        assert result == []

    def test_index_placeholder_resolves(self, tmp_path):
        """Index placeholder should resolve to file from audio_files list."""
        audio_file = tmp_path / "sound.mp3"
        audio_file.touch()

        result = resolve_audio_files("[audio: 0]", ["sound.mp3"], tmp_path)
        assert len(result) == 1
        assert result[0] == audio_file

    def test_index_out_of_range(self, tmp_path):
        """Out of range index should be skipped."""
        result = resolve_audio_files("[audio: 5]", ["sound.mp3"], tmp_path)
        assert result == []

    def test_filename_placeholder_resolves(self, tmp_path):
        """Filename placeholder should resolve directly."""
        audio_file = tmp_path / "word.mp3"
        audio_file.touch()

        result = resolve_audio_files("[audio: word.mp3]", [], tmp_path)
        assert len(result) == 1
        assert result[0] == audio_file

    def test_missing_file_skipped(self, tmp_path):
        """Missing files should be skipped."""
        result = resolve_audio_files("[audio: missing.mp3]", [], tmp_path)
        assert result == []

    def test_multiple_files(self, tmp_path):
        """Multiple placeholders should resolve to multiple files."""
        file1 = tmp_path / "a.mp3"
        file2 = tmp_path / "b.mp3"
        file1.touch()
        file2.touch()

        result = resolve_audio_files(
            "[audio: 0] [audio: b.mp3]", ["a.mp3"], tmp_path
        )
        assert len(result) == 2
        assert result[0] == file1
        assert result[1] == file2


class TestAudioAvailability:
    """Tests for audio availability checking."""

    def test_available_on_macos_with_afplay(self):
        """afplay should be detected on macOS when available."""
        reset_audio_cache()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
        ):
            available, cmd = _check_audio_available()
            assert available is True
            assert cmd == "afplay"

        reset_audio_cache()

    def test_unavailable_on_macos_without_afplay(self):
        """afplay should not be available when not in PATH on macOS."""
        reset_audio_cache()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value=None),
        ):
            available, cmd = _check_audio_available()
            assert available is False
            assert cmd is None

        reset_audio_cache()

    def test_available_on_linux_with_aplay(self):
        """aplay should be detected on Linux when available."""
        reset_audio_cache()

        def mock_which(player):
            if player == "aplay":
                return "/usr/bin/aplay"
            return None

        with (
            patch("sys.platform", "linux"),
            patch("shutil.which", side_effect=mock_which),
        ):
            available, cmd = _check_audio_available()
            assert available is True
            assert cmd == "aplay"

        reset_audio_cache()

    def test_available_on_linux_with_paplay(self):
        """paplay should be preferred on Linux when available."""
        reset_audio_cache()

        def mock_which(player):
            if player in ["paplay", "aplay"]:
                return f"/usr/bin/{player}"
            return None

        with (
            patch("sys.platform", "linux"),
            patch("shutil.which", side_effect=mock_which),
        ):
            available, cmd = _check_audio_available()
            assert available is True
            assert cmd == "paplay"  # paplay should be preferred over aplay

        reset_audio_cache()

    def test_available_on_linux_with_mpv(self):
        """mpv should be used on Linux when preferred players not available."""
        reset_audio_cache()

        def mock_which(player):
            if player == "mpv":
                return "/usr/bin/mpv"
            return None

        with (
            patch("sys.platform", "linux"),
            patch("shutil.which", side_effect=mock_which),
        ):
            available, cmd = _check_audio_available()
            assert available is True
            assert cmd == "mpv"

        reset_audio_cache()

    def test_unavailable_on_linux_without_players(self):
        """Should not be available on Linux when no suitable players found."""
        reset_audio_cache()

        with patch("sys.platform", "linux"):
            with patch("shutil.which", return_value=None):
                available, cmd = _check_audio_available()
                assert available is False
                assert cmd is None

        reset_audio_cache()

    def test_unavailable_on_unsupported_platform(self):
        """Should not be available on unsupported platforms."""
        reset_audio_cache()

        with patch("sys.platform", "win32"):
            available, cmd = _check_audio_available()
            assert available is False
            assert cmd is None

        reset_audio_cache()

    def test_is_audio_playback_available_delegates(self):
        """is_audio_playback_available should use _check_audio_available."""
        reset_audio_cache()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
        ):
            result = is_audio_playback_available()
            assert result is True

        reset_audio_cache()

    def test_unavailable_message_on_linux(self):
        """Should provide helpful message on Linux when no players available."""
        reset_audio_cache()

        with patch("sys.platform", "linux"):
            with patch("shutil.which", return_value=None):
                from clanki.audio import get_audio_unavailable_message
                msg = get_audio_unavailable_message()
                assert "No suitable audio player found" in msg
                assert "paplay" in msg
                assert "aplay" in msg

        reset_audio_cache()

    def test_unavailable_message_on_macos(self):
        """Should provide macOS-specific message when afplay not available."""
        reset_audio_cache()

        with patch("sys.platform", "darwin"):
            with patch("shutil.which", return_value=None):
                from clanki.audio import get_audio_unavailable_message
                msg = get_audio_unavailable_message()
                assert "afplay not found" in msg

        reset_audio_cache()

    def test_unavailable_message_on_unsupported_platform(self):
        """Should provide generic message on unsupported platforms."""
        reset_audio_cache()

        with patch("sys.platform", "win32"):
            from clanki.audio import get_audio_unavailable_message
            msg = get_audio_unavailable_message()
            assert "Audio playback not supported" in msg

        reset_audio_cache()


class TestPlayAudioFiles:
    """Tests for play_audio_files function."""

    def test_empty_list(self):
        """Empty file list should return True."""
        result = play_audio_files([])
        assert result is True

    def test_unavailable_returns_false(self, tmp_path):
        """Should return False when audio unavailable."""
        reset_audio_cache()

        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        with patch("sys.platform", "linux"):
            with patch("shutil.which", return_value=None):
                errors = []
                result = play_audio_files([audio_file], on_error=errors.append)
                assert result is False
                assert len(errors) == 1

        reset_audio_cache()

    def test_plays_with_aplay_on_linux(self, tmp_path):
        """Should play files with aplay on Linux."""
        reset_audio_cache()

        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        def mock_which(player):
            if player == "aplay":
                return "/usr/bin/aplay"
            return None

        with (
            patch("sys.platform", "linux"),
            patch("shutil.which", side_effect=mock_which),
            patch("subprocess.Popen") as mock_popen,
        ):
            mock_popen.return_value = MagicMock()
            result = play_audio_files([audio_file])
            assert result is True
            mock_popen.assert_called_once()
            # Check that the command contains aplay
            call_args = mock_popen.call_args[0][0]
            assert "aplay" in call_args
            assert str(audio_file) in call_args

        reset_audio_cache()

    def test_plays_with_paplay_on_linux(self, tmp_path):
        """Should play files with paplay on Linux."""
        reset_audio_cache()

        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        def mock_which(player):
            if player in ["paplay", "aplay"]:
                return f"/usr/bin/{player}"
            return None

        with (
            patch("sys.platform", "linux"),
            patch("shutil.which", side_effect=mock_which),
            patch("subprocess.Popen") as mock_popen,
        ):
            mock_popen.return_value = MagicMock()
            result = play_audio_files([audio_file])
            assert result is True
            mock_popen.assert_called_once()
            # Check that the command contains paplay (preferred over aplay)
            call_args = mock_popen.call_args[0][0]
            assert "paplay" in call_args
            assert str(audio_file) in call_args

        reset_audio_cache()

    def test_plays_existing_files(self, tmp_path):
        """Should play existing files when afplay available."""
        reset_audio_cache()

        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
            patch("subprocess.Popen") as mock_popen,
        ):
            mock_popen.return_value = MagicMock()
            result = play_audio_files([audio_file])
            assert result is True
            mock_popen.assert_called_once()

        reset_audio_cache()

    def test_skips_missing_files(self, tmp_path):
        """Should skip files that don't exist."""
        reset_audio_cache()

        missing_file = tmp_path / "missing.mp3"

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
            patch("subprocess.Popen") as mock_popen,
        ):
            # File doesn't exist, so subprocess should not be called
            result = play_audio_files([missing_file])
            # Returns True because no error, just nothing to play
            assert result is True
            # Verify subprocess was never called for missing file
            mock_popen.assert_not_called()

        reset_audio_cache()


class TestPlayAudioForSide:
    """Tests for play_audio_for_side function."""

    def test_no_audio_files(self, tmp_path):
        """Should return True when no audio files to play."""
        result = play_audio_for_side(
            text="Hello",
            audio_files=[],
            media_dir=tmp_path,
        )
        assert result is True

    def test_no_media_dir(self):
        """Should return True when no media dir."""
        result = play_audio_for_side(
            text="[audio: 0]",
            audio_files=["test.mp3"],
            media_dir=None,
        )
        assert result is True

    def test_plays_resolved_files(self, tmp_path):
        """Should play resolved audio files."""
        reset_audio_cache()

        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
            patch("subprocess.Popen") as mock_popen,
        ):
            mock_popen.return_value = MagicMock()
            result = play_audio_for_side(
                text="[audio: 0]",
                audio_files=["test.mp3"],
                media_dir=tmp_path,
            )
            assert result is True
            mock_popen.assert_called_once()

        reset_audio_cache()


class TestAudioPlaceholderDataclass:
    """Tests for AudioPlaceholder dataclass."""

    def test_index_placeholder(self):
        """Index placeholder should have correct properties."""
        placeholder = AudioPlaceholder(value="0", start=0, end=10)
        assert placeholder.is_index is True
        assert placeholder.index == 0

    def test_filename_placeholder(self):
        """Filename placeholder should have correct properties."""
        placeholder = AudioPlaceholder(value="sound.mp3", start=0, end=20)
        assert placeholder.is_index is False
        assert placeholder.index is None

    def test_multi_digit_index(self):
        """Multi-digit index should work."""
        placeholder = AudioPlaceholder(value="123", start=0, end=10)
        assert placeholder.is_index is True
        assert placeholder.index == 123


class TestPlayAudioByIndex:
    """Tests for play_audio_by_index function."""

    def test_no_audio_files(self, tmp_path):
        """Should return False when no audio files."""
        errors = []
        result = play_audio_by_index(
            text="Hello",
            audio_files=[],
            media_dir=tmp_path,
            index=1,
            on_error=errors.append,
        )
        assert result is False
        assert len(errors) == 1
        assert "No audio files" in errors[0]

    def test_invalid_index_too_high(self, tmp_path):
        """Should return False for index beyond available files."""
        audio_file = tmp_path / "test.mp3"
        audio_file.touch()

        errors = []
        result = play_audio_by_index(
            text="[audio: 0]",
            audio_files=["test.mp3"],
            media_dir=tmp_path,
            index=5,  # Only 1 file available
            on_error=errors.append,
        )
        assert result is False
        assert len(errors) == 1
        assert "not found" in errors[0]

    def test_valid_index_plays_file(self, tmp_path):
        """Valid index should play the correct file."""
        reset_audio_cache()

        file1 = tmp_path / "a.mp3"
        file2 = tmp_path / "b.mp3"
        file1.touch()
        file2.touch()

        with (
            patch("sys.platform", "darwin"),
            patch("shutil.which", return_value="/usr/bin/afplay"),
            patch("subprocess.Popen") as mock_popen,
        ):
            mock_popen.return_value = MagicMock()
            result = play_audio_by_index(
                text="[audio: 0] [audio: 1]",
                audio_files=["a.mp3", "b.mp3"],
                media_dir=tmp_path,
                index=2,  # Should play b.mp3
            )
            assert result is True
            mock_popen.assert_called_once()
            # Verify the command contains b.mp3
            call_args = mock_popen.call_args[0][0]
            assert "b.mp3" in call_args
            assert "a.mp3" not in call_args

        reset_audio_cache()
