from app.knowledge import find_answer

def test_card_block():
    assert "block it immediately" in find_answer("How can I block debit card?")

def test_unknown():
    assert find_answer("what is the lottery result") is None
