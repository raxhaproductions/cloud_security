from conftest import ADMIN, FakeLLM

from autobot.whatsapp import Incoming

CUSTOMER = "923004444444"
_n = 0


def say(bot, text, phone=CUSTOMER):
    global _n
    _n += 1
    replies = bot.process(Incoming(msg_id=f"m{_n}", phone=phone, text=text, profile_name="Ali"))
    return [r.text for r in replies if r.to == phone]


def register(bot):
    say(bot, "Salam, I want to buy a car")
    say(bot, "My name is Ali Khan")
    say(bot, "35202-1234567-1")
    say(bot, "Lahore")
    say(bot, "1")
    return say(bot, "Corolla 2018, budget 45 lakh")


def test_full_registration_writes_excel(make_bot):
    bot = make_bot()
    replies = register(bot)
    assert "Ali Khan" in replies[0]

    row = bot.store.find_customer(CUSTOMER)
    assert row["name"] == "Ali Khan"
    assert row["cnic"] == "35202-1234567-1"
    assert row["city"] == "Lahore"
    assert row["interest"] == "Buy a vehicle"
    assert row["details"] == "Corolla 2018, budget 45 lakh"
    assert row["status"] == "New lead"
    # Admin was told about the new lead.
    assert any(to == ADMIN and "New lead" in body for to, body in bot.sender.sent)


def test_invalid_cnic_is_asked_again_then_skipped(make_bot):
    bot = make_bot()
    say(bot, "hi")
    say(bot, "Sara")
    assert "valid CNIC" in say(bot, "123")[0]
    assert "city" in say(bot, "skip")[0].lower()
    assert bot.store.find_customer(CUSTOMER)["cnic"] == "Not provided"


def test_interest_keywords_and_bad_option(make_bot):
    bot = make_bot()
    for text in ("hi", "Sara", "skip", "Karachi"):
        say(bot, text)
    assert "number from 1 to 5" in say(bot, "hmm")[0]
    assert "problem" in say(bot, "my car needs repair")[0]


def test_after_registration_llm_answers(make_bot):
    llm = FakeLLM(answers="We are open 10 AM to 8 PM.")
    bot = make_bot(llm)
    register(bot)
    assert say(bot, "What are your timings?") == ["We are open 10 AM to 8 PM."]
    assert "What are your timings?" in llm.questions


def test_after_registration_without_llm_marks_pending(make_bot):
    bot = make_bot()
    register(bot)
    assert "get back to you" in say(bot, "Do you have a Civic?")[0]
    assert bot.store.find_customer(CUSTOMER)["status"] == "Pending reply"


def test_handoff_pauses_bot_and_admin_reply(make_bot):
    bot = make_bot()
    register(bot)
    assert "team" in say(bot, "I want to talk to a human")[0]
    assert say(bot, "hello?") == []  # bot stays quiet while staff handle it

    say(bot, f"/reply {CUSTOMER} Hi Ali, Civic is available.", phone=ADMIN)
    assert (CUSTOMER, "Hi Ali, Civic is available.") in bot.sender.sent
    say(bot, f"/resume {CUSTOMER}", phone=ADMIN)
    assert say(bot, "thanks") != []


def test_duplicate_webhook_is_ignored(make_bot):
    bot = make_bot()
    msg = Incoming(msg_id="same", phone=CUSTOMER, text="hi")
    assert bot.process(msg)
    assert bot.process(msg) == []


def test_media_message(make_bot):
    bot = make_bot()
    replies = bot.process(Incoming(msg_id="img1", phone=CUSTOMER, text="", kind="image"))
    assert "text" in replies[0].text


def test_year_in_text_is_not_a_menu_number(make_bot):
    bot = make_bot()
    for text in ("hi", "Sara", "skip", "Karachi"):
        say(bot, text)
    assert "expected price" in say(bot, "I want to sell my 2015 Civic")[0]
