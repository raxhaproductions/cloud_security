from autobot.validators import clean_city, clean_name, normalize_cnic, normalize_phone


def test_cnic_formats():
    assert normalize_cnic("3520212345671") == "35202-1234567-1"
    assert normalize_cnic("35202-1234567-1") == "35202-1234567-1"
    assert normalize_cnic("my cnic is 35202 1234567 1") == "35202-1234567-1"
    assert normalize_cnic("12345") is None


def test_phone_formats():
    assert normalize_phone("0300-1234567") == "923001234567"
    assert normalize_phone("+92 300 1234567") == "923001234567"
    assert normalize_phone("3001234567") == "923001234567"
    assert normalize_phone(923001234567) == "923001234567"
    assert normalize_phone("00923001234567") == "923001234567"


def test_names():
    assert clean_name("ali khan") == "Ali Khan"
    assert clean_name("My name is Ahmed Raza") == "Ahmed Raza"
    assert clean_name("mera naam Bilal hai") == "Bilal"
    assert clean_name("AoA, I am Sara") == "Sara"
    assert clean_name("12345") is None
    assert clean_name("") is None


def test_cities():
    assert clean_city("lahore") == "Lahore"
    assert clean_city("I am from Karachi") == "Karachi"
    assert clean_city("main Rawalpindi se hoon") == "Rawalpindi"
