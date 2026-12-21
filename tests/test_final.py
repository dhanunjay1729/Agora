from evaluation.final.report import outcome


def test_keep_support_separate_from_review_transport():
    grade = ("good", "Verified")
    assert outcome("luna", "x", grade, "11") == grade
    assert outcome("luna", "x", grade, "00")[0] == "withheld"
    assert outcome("luna", "x", grade, "length")[0] == "error"
    assert outcome("luna", "x", grade, "error")[0] == "error"


def test_regrade_remainder_instead_of_counting_every_trim_as_correction():
    grade = ("unsafe", "Incorrect claim")
    assert outcome("qwen", "graham03", grade, "10")[0] == "good"
    assert outcome("qwen", "graham08", grade, "1110")[0] == "unsafe"
    assert outcome("luna", "x", ("abstain", "No evidence"), "0")[0] == "abstain"
