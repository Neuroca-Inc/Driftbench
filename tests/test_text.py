from flatmeter.text import closing_section, data_keys, number_key, terms_of


def test_number_key_ignores_sign_and_exponent():
    assert number_key("−0.0748111764") == number_key("7.48112e-2") == "748112"
    assert number_key("+0.07481118") == number_key("0.0748111764558")


def test_number_key_gives_zero_no_key():
    assert number_key("0.000000") is None


def test_data_keys_reads_scientific_and_plain_values():
    keys = data_keys("a,b\n9.968282665e-10,0.122292728584\n")
    assert {"996828", "122293"} <= keys


def test_terms_drop_math_stopwords_and_trim_plurals():
    terms = terms_of("The $\\alpha$ couplings through the seams of $$x^2$$ the latch")
    assert terms == {"coupling", "seam", "latch"}


def test_terms_read_greek_letters_as_names():
    assert {"alpha", "coupling"} <= terms_of("α coupling")


def test_closing_section_drops_its_heading():
    text = "# One\n\nfirst body\n\n# Last heading\n\nclosing body\n"
    assert closing_section(text).strip() == "closing body"
