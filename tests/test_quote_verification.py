"""
Tests for the deterministic verification of quotes.
"""

from evidence_ledger import quote_verification
from evidence_ledger import schemas


def build_interview() -> schemas.Interview:

    turn_specifications = [
        ("T01", "interviewer", "Wouldn't automatic reminders have solved that problem for you?"),
        ("T02", "interviewee", "Maybe? I don't know. They knew the invoice was there, and the real problem was scope."),
        ("T03", "interviewer", "What do you do differently now?"),
        ("T04", "interviewee", "I ask for thirty percent upfront before I write a line of code."),
        ("T05", "interviewer", "And for big projects?"),
        ("T06", "interviewee", "I ask for thirty percent upfront before I write a line of code, every time.")
    ]

    return schemas.Interview(
        interview_identifier = "07",
        interviewee_label = "Interviewee 07",
        role = "Developer",
        segment = "Developer",
        experience = "",
        location = "",
        interview_date = "",
        source_name = "test",
        turns = [
            schemas.InterviewTurn(turn_identifier = turn_identifier, speaker_role = speaker_role, text = text)
            for turn_identifier, speaker_role, text in turn_specifications
        ]
    )



def test_exact_quote_ignores_case_punctuation_and_curly_apostrophes():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(
        quote = "they KNEW the invoice was there - and the real problem was scope",
        interview = build_interview()
    )
    assert (verification_status, turn_identifier) == ("exact", "T02")

    verification_status, turn_identifier = quote_verifier.verify_quote(quote = "Maybe? I don’t know. They knew the invoice", interview = build_interview())
    assert (verification_status, turn_identifier) == ("exact", "T02")



def test_quote_with_a_small_difference_is_near_exact():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(
        quote = "Maybe? I don't know. They knew the invoice was there, and the main problem was scope.",
        interview = build_interview()
    )

    assert (verification_status, turn_identifier) == ("near_exact", "T02")



def test_quote_from_the_interviewer_is_caught():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(
        quote = "automatic reminders have solved that problem",
        interview = build_interview()
    )

    assert (verification_status, turn_identifier) == ("interviewer_words", "T01")



def test_invented_quote_is_not_found():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(
        quote = "I would happily pay fifty euros a month for reminders.",
        interview = build_interview()
    )

    assert (verification_status, turn_identifier) == ("not_found", None)



def test_very_short_quote_is_rejected():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(quote = "Maybe?", interview = build_interview())

    assert (verification_status, turn_identifier) == ("too_short", None)



def test_ellipsis_fragments_must_appear_in_order():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, _ = quote_verifier.verify_quote(quote = "They knew the invoice was there ... the real problem was scope", interview = build_interview())
    assert verification_status == "exact"

    verification_status, _ = quote_verifier.verify_quote(quote = "the real problem was scope … They knew the invoice was there", interview = build_interview())
    assert verification_status != "exact"



def test_the_cited_turn_wins_when_a_phrase_repeats():

    quote_verifier = quote_verification.QuoteVerifier()

    verification_status, turn_identifier = quote_verifier.verify_quote(
        quote = "I ask for thirty percent upfront before I write a line of code",
        interview = build_interview(),
        cited_turn_identifier = "T06"
    )

    assert (verification_status, turn_identifier) == ("exact", "T06")
