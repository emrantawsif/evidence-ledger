"""
Reading, parsing and scrubbing interview transcripts.

Personal data is removed here, before any text can reach a language model:
the interviewee's name, other names listed in the header, e-mail addresses,
telephone numbers and links are replaced with placeholders.
"""

import pathlib
import re
from typing import Dict, List, Optional, Tuple

from evidence_ledger import schemas


HEADER_SEPARATOR = "---"
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINK_PATTERN = re.compile(r"(?:https?://|www\.)\S+")
PHONE_PATTERN = re.compile(r"(?<![\w+])(?:\+|00|0)\d[\d\s\-/().]{6,}\d(?!\w)")
SPEAKER_PATTERN = re.compile(r"^\s*([^\W\d_][^:\n]{0,39}):\s*(.*)$")



class TranscriptParser:

    def __init__(self, parser_parameters: Optional[dict] = None):
        """
        Initialise the parser with its default parameters and any overrides.

        Parameters
        ----------
        parser_parameters : dict, optional
            Overrides for the default parsing and scrubbing parameters.
        """

        self.__initialize_variables()
        self.update_parser_parameters(parser_parameters)


    def __initialize_variables(self):

        self.parser_parameters = {
            "interviewer_labels": ["interviewer"],
            "interviewee_label_template": "Interviewee {interview_identifier}",
            "required_header_fields": ["interview", "segment"],
            "email_placeholder": "[email]",
            "phone_placeholder": "[phone]",
            "link_placeholder": "[link]",
            "interviewee_name_placeholder": "[interviewee]",
            "other_name_placeholder": "[name]",
            "minimum_phone_digits": 8,
            "minimum_name_part_characters": 3,
            "transcript_file_pattern": "*.txt"
        }


    def update_parser_parameters(self, parser_parameters: dict):

        if parser_parameters:
            self.parser_parameters.update(parser_parameters)


    def load_directory(self, directory_path: str) -> List[schemas.Interview]:
        """
        Parse every transcript file in a directory, in file-name order.

        Parameters
        ----------
        directory_path : str
            The directory that holds the transcript files.

        Returns
        -------
        list of Interview
            The parsed and scrubbed interviews.

        Raises
        ------
        ValueError
            If the directory holds no transcript files, or a file is malformed.
        """

        directory = pathlib.Path(directory_path)
        transcript_paths = sorted(directory.glob(self.parser_parameters["transcript_file_pattern"]))

        if not transcript_paths:
            raise ValueError(f"No transcript files were found in {directory}.")

        interviews = []
        for transcript_path in transcript_paths:
            transcript_text = transcript_path.read_text(encoding = "utf-8")
            interviews.append(self.parse_text(transcript_text = transcript_text, source_name = transcript_path.name))

        return interviews


    def parse_text(self, transcript_text: str, source_name: str) -> schemas.Interview:
        """
        Parse one transcript and remove the personal data it contains.

        Parameters
        ----------
        transcript_text : str
            The full transcript, with its header, separator and conversation.
        source_name : str
            A name for the transcript, used in error messages.

        Returns
        -------
        Interview
            The interview with numbered, scrubbed turns.

        Raises
        ------
        ValueError
            If the header separator, a required header field or the
            conversation itself is missing.
        """

        header_text, body_text = self.__split_header(transcript_text = transcript_text, source_name = source_name)
        header_fields = self.__parse_header(header_text = header_text)

        for field_name in self.parser_parameters["required_header_fields"]:
            if not header_fields.get(field_name):
                raise ValueError(f"{source_name}: the header has no '{field_name.capitalize()}:' line.")

        interview_identifier = header_fields["interview"].strip()
        interviewee_name = header_fields.get("interviewee", "").strip()
        other_names = [name.strip() for name in header_fields.get("redact", "").split(";") if name.strip()]

        raw_turns = self.__split_turns(body_text = body_text, interviewee_name = interviewee_name)
        if not raw_turns:
            raise ValueError(f"{source_name}: no speaker turns were found after the '{HEADER_SEPARATOR}' line.")

        interviewee_name_patterns = self.__build_name_patterns(names = [interviewee_name])
        other_name_patterns = self.__build_name_patterns(names = other_names)

        turns = []
        redaction_count = 0
        for turn_index, (speaker_role, turn_text) in enumerate(raw_turns):
            scrubbed_text, turn_redaction_count = self.scrub_text(
                text = turn_text,
                interviewee_name_patterns = interviewee_name_patterns,
                other_name_patterns = other_name_patterns
            )
            redaction_count += turn_redaction_count
            turns.append(
                schemas.InterviewTurn(
                    turn_identifier = f"T{turn_index + 1:02d}",
                    speaker_role = speaker_role,
                    text = scrubbed_text
                )
            )

        return schemas.Interview(
            interview_identifier = interview_identifier,
            interviewee_label = self.parser_parameters["interviewee_label_template"].format(interview_identifier = interview_identifier),
            role = header_fields.get("role", ""),
            segment = header_fields["segment"].strip(),
            experience = header_fields.get("experience", ""),
            location = header_fields.get("location", ""),
            interview_date = header_fields.get("date", ""),
            source_name = source_name,
            turns = turns,
            redaction_count = redaction_count
        )


    def scrub_text(
            self,
            text: str,
            interviewee_name_patterns: List[re.Pattern],
            other_name_patterns: List[re.Pattern]
    ) -> Tuple[str, int]:
        """
        Replace personal data in a piece of text with placeholders.

        Links are replaced before e-mail addresses so that an address inside a
        link is not split, and names are replaced last so that a name inside an
        address does not leave the rest of the address behind.

        Parameters
        ----------
        text : str
            The text to scrub.
        interviewee_name_patterns : list of re.Pattern
            Patterns for the interviewee's name and its parts.
        other_name_patterns : list of re.Pattern
            Patterns for other names listed in the header.

        Returns
        -------
        tuple of (str, int)
            The scrubbed text and the number of replacements made.
        """

        redaction_count = 0

        text, replacement_count = LINK_PATTERN.subn(self.parser_parameters["link_placeholder"], text)
        redaction_count += replacement_count

        text, replacement_count = EMAIL_PATTERN.subn(self.parser_parameters["email_placeholder"], text)
        redaction_count += replacement_count

        text, replacement_count = self.__scrub_phone_numbers(text = text)
        redaction_count += replacement_count

        for name_pattern in interviewee_name_patterns:
            text, replacement_count = name_pattern.subn(self.parser_parameters["interviewee_name_placeholder"], text)
            redaction_count += replacement_count

        for name_pattern in other_name_patterns:
            text, replacement_count = name_pattern.subn(self.parser_parameters["other_name_placeholder"], text)
            redaction_count += replacement_count

        return text, redaction_count


    def __scrub_phone_numbers(self, text: str) -> Tuple[str, int]:

        scrubbed_parts = []
        replacement_count = 0
        previous_end = 0

        for phone_match in PHONE_PATTERN.finditer(text):
            digit_count = sum(character.isdigit() for character in phone_match.group(0))

            # short digit runs are amounts or dates rather than telephone numbers, so they are kept
            if digit_count < self.parser_parameters["minimum_phone_digits"]:
                continue

            scrubbed_parts.append(text[previous_end:phone_match.start()])
            scrubbed_parts.append(self.parser_parameters["phone_placeholder"])
            previous_end = phone_match.end()
            replacement_count += 1

        scrubbed_parts.append(text[previous_end:])
        return "".join(scrubbed_parts), replacement_count


    def __build_name_patterns(self, names: List[str]) -> List[re.Pattern]:

        name_variants = set()
        for name in names:
            if not name:
                continue
            name_variants.add(name)
            for name_part in name.split():
                if len(name_part) >= self.parser_parameters["minimum_name_part_characters"]:
                    name_variants.add(name_part)

        # longer variants first, so that a full name is replaced as one unit
        ordered_variants = sorted(name_variants, key = len, reverse = True)
        return [re.compile(rf"\b{re.escape(variant)}\b", flags = re.IGNORECASE) for variant in ordered_variants]


    def __split_header(self, transcript_text: str, source_name: str) -> Tuple[str, str]:

        lines = transcript_text.replace("\r\n", "\n").split("\n")
        for line_index, line in enumerate(lines):
            if line.strip() == HEADER_SEPARATOR:
                return "\n".join(lines[:line_index]), "\n".join(lines[line_index + 1:])

        raise ValueError(f"{source_name}: the transcript has no '{HEADER_SEPARATOR}' line between the header and the conversation.")


    def __parse_header(self, header_text: str) -> Dict[str, str]:

        header_fields = {}
        for line in header_text.split("\n"):
            if ":" not in line:
                continue
            field_name, field_value = line.split(":", 1)
            header_fields[field_name.strip().lower()] = field_value.strip()

        return header_fields


    def __split_turns(self, body_text: str, interviewee_name: str) -> List[Tuple[str, str]]:

        interviewer_labels = {label.lower() for label in self.parser_parameters["interviewer_labels"]}
        interviewee_labels = {"interviewee"}
        if interviewee_name:
            interviewee_labels.add(interviewee_name.lower())
            interviewee_labels.add(interviewee_name.split()[0].lower())

        raw_turns = []
        for line in body_text.split("\n"):
            if not line.strip():
                continue

            speaker_match = SPEAKER_PATTERN.match(line)
            speaker_label = speaker_match.group(1).strip().lower() if speaker_match else None

            if speaker_label in interviewer_labels:
                raw_turns.append(["interviewer", speaker_match.group(2).strip()])
            elif speaker_label in interviewee_labels:
                raw_turns.append(["interviewee", speaker_match.group(2).strip()])
            elif raw_turns:
                # a line without a known speaker label continues the previous turn
                raw_turns[-1][1] = (raw_turns[-1][1] + " " + line.strip()).strip()

        return [(speaker_role, turn_text) for speaker_role, turn_text in raw_turns if turn_text]
