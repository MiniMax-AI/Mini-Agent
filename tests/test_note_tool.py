"""Test cases for Session Note Tool."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from mini_agent.tools.note_tool import RecallNoteTool, SessionNoteTool


@pytest.mark.asyncio
async def test_record_and_recall_notes():
    """Test recording and recalling notes."""
    print("\n=== Testing Note Record and Recall ===")

    with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
        note_file = f.name

    try:
        # Create tools
        record_tool = SessionNoteTool(memory_file=note_file)
        recall_tool = RecallNoteTool(memory_file=note_file)

        # Record a note
        result = await record_tool.execute(
            content="User prefers concise responses",
            category="user_preference",
        )
        assert result.success
        print(f"Record result: {result.content}")

        # Record another note
        result = await record_tool.execute(
            content="Project uses Python 3.12",
            category="project_info",
        )
        assert result.success
        print(f"Record result: {result.content}")

        # Recall all notes
        result = await recall_tool.execute()
        assert result.success
        assert "User prefers concise responses" in result.content
        assert "Python 3.12" in result.content
        print(f"\nAll notes:\n{result.content}")

        # Recall filtered by category
        result = await recall_tool.execute(category="user_preference")
        assert result.success
        assert "User prefers concise responses" in result.content
        assert "Python 3.12" not in result.content
        print(f"\nFiltered notes:\n{result.content}")

        print("✅ Note record and recall test passed")

    finally:
        Path(note_file).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_empty_notes():
    """Test recalling empty notes."""
    print("\n=== Testing Empty Notes ===")

    with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
        note_file = f.name

    # Delete the file to test empty state
    Path(note_file).unlink()

    try:
        recall_tool = RecallNoteTool(memory_file=note_file)

        # Recall empty notes
        result = await recall_tool.execute()
        assert result.success
        assert "No notes recorded yet" in result.content
        print(f"Empty notes result: {result.content}")

        print("✅ Empty notes test passed")

    finally:
        Path(note_file).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_note_persistence():
    """Test that notes persist across tool instances."""
    print("\n=== Testing Note Persistence ===")

    with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
        note_file = f.name

    try:
        # First instance - record note
        record_tool1 = SessionNoteTool(memory_file=note_file)
        result = await record_tool1.execute(
            content="Important fact to remember",
            category="test",
        )
        assert result.success

        # Second instance - recall note (simulates new session)
        recall_tool2 = RecallNoteTool(memory_file=note_file)
        result = await recall_tool2.execute()
        assert result.success
        assert "Important fact to remember" in result.content
        print(f"Persisted note: {result.content}")

        print("✅ Note persistence test passed")

    finally:
        Path(note_file).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_append_preserves_existing_utf8_notes(tmp_path):
    """Test appending a note retains existing UTF-8 notes."""
    note_file = tmp_path / "notes.json"
    original = "中文 🙂"
    note_file.write_text(
        json.dumps([{"content": original}], ensure_ascii=False),
        encoding="utf-8",
    )

    result = await SessionNoteTool(memory_file=str(note_file)).execute("ASCII note")
    assert result.success

    notes = json.loads(note_file.read_text(encoding="utf-8"))
    assert [note["content"] for note in notes] == [original, "ASCII note"]

    recall_result = await RecallNoteTool(memory_file=str(note_file)).execute()
    assert recall_result.success
    assert original in recall_result.content
    assert "ASCII note" in recall_result.content


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_content",
    [
        b'[{"content": "\xff"}]',
        b"not valid json",
    ],
)
async def test_unreadable_notes_file_reports_error_and_is_preserved(
    tmp_path, invalid_content
):
    """Test an unreadable notes file is reported without being overwritten."""
    note_file = tmp_path / "notes.json"
    note_file.write_bytes(invalid_content)

    record_result = await SessionNoteTool(memory_file=str(note_file)).execute(
        "ASCII note"
    )
    assert not record_result.success
    assert record_result.error is not None
    assert "Failed to record note" in record_result.error
    assert note_file.read_bytes() == invalid_content

    recall_result = await RecallNoteTool(memory_file=str(note_file)).execute()
    assert not recall_result.success
    assert recall_result.error is not None
    assert "Failed to recall notes" in recall_result.error


def test_notes_work_under_ascii_locale(tmp_path):
    """Test recording, recalling, and appending UTF-8 notes under a C locale."""
    script = tmp_path / "check_notes.py"
    script.write_text(
        """
import asyncio
import json
from pathlib import Path

from mini_agent.tools.note_tool import RecallNoteTool, SessionNoteTool

async def main():
    root = Path.cwd()
    original = "\\u4e2d\\u6587 \\U0001f642"
    record = await SessionNoteTool(str(root / "new.json")).execute(original)
    assert record.success, record.error
    recorded = json.loads((root / "new.json").read_text(encoding="utf-8"))
    assert recorded[0]["content"] == original

    path = root / "existing.json"
    path.write_text(
        json.dumps([{"content": original}], ensure_ascii=False),
        encoding="utf-8",
    )
    recall = await RecallNoteTool(str(path)).execute()
    assert recall.success, recall.error
    assert original in recall.content

    append = await SessionNoteTool(str(path)).execute("ASCII note")
    assert append.success, append.error
    notes = json.loads(path.read_text(encoding="utf-8"))
    assert [note["content"] for note in notes] == [original, "ASCII note"]

asyncio.run(main())
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.update({"LC_ALL": "C", "PYTHONCOERCECLOCALE": "0", "PYTHONUTF8": "0"})
    env["PYTHONPATH"] = os.pathsep.join(
        filter(
            None,
            [str(Path(__file__).resolve().parents[1]), env.get("PYTHONPATH")],
        )
    )

    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr


async def main():
    """Run all session note tool tests."""
    print("=" * 80)
    print("Running Session Note Tool Tests")
    print("=" * 80)

    await test_record_and_recall_notes()
    await test_empty_notes()
    await test_note_persistence()

    print("\n" + "=" * 80)
    print("All Session Note Tool tests passed! ✅")
    print("=" * 80)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
