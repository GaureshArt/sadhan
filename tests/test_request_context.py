from sadhan.compaction import request_messages
from sadhan.messages import Message, ToolResultBlock


def test_only_older_successful_duplicates_are_shortened():
    text = "evidence" * 500
    old = ToolResultBlock(tool_use_id="1", content=text)
    failed = ToolResultBlock(tool_use_id="2", content=text, exit_code=1)
    new = ToolResultBlock(tool_use_id="3", content=text)
    history = [Message.user(text), Message(role="user", content=[old, failed]), Message(role="user", content=[new])]
    request = request_messages(history)
    assert request[0].text == text
    assert request[1].content[0].tool_use_id == "1"
    assert "Identical" in request[1].content[0].content
    assert request[1].content[1] == failed
    assert request[2].content == [new]
    assert history[1].content[0].content == text
