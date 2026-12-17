from app.services.processing import TextCleaner


def test_pdf_bullet_glyphs_become_dashes():
    raw = "Ngành CNTT là:\n\ue12c số người học rất đông,\n\uf0b7  tự học lập trình"
    assert TextCleaner().clean(raw) == "Ngành CNTT là: - số người học rất đông, - tự học lập trình"


def test_vietnamese_text_untouched():
    assert TextCleaner().clean("  Bác sĩ   cần\n\nkiên nhẫn  ") == "Bác sĩ cần kiên nhẫn"
