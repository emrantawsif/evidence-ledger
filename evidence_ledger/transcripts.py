"""
Reading, parsing and scrubbing interview transcripts.

Two kinds of transcript are accepted. Evidence Ledger's own format has a short
header with the interview number and customer group. Any other transcript,
such as a Zoom, Teams or Google Meet caption file, an Otter export, a Word
document or plain "Name: text" lines, is first split into speaker turns, and
the founder then says which speaker is the interviewer.

Personal data is removed here, before any text can reach a language model:
the speakers' names, other names the founder lists, e-mail addresses,
telephone numbers and links are replaced with placeholders.
"""

import collections
import io
import pathlib
import re
import zipfile
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree

from evidence_ledger import schemas


HEADER_SEPARATOR = "---"
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINK_PATTERN = re.compile(r"(?:https?://|www\.)\S+")
PHONE_PATTERN = re.compile(r"(?<![\w+])(?:\+|00|0)\d[\d\s\-/().]{6,}\d(?!\w)")
SPEAKER_PATTERN = re.compile(r"^\s*([^\W\d_][^:\n]{0,39}):\s*(.*)$")
CUE_TIMING_PATTERN = re.compile(r"\d{1,2}:\d{1,2}(?::\d{1,2})?(?:[.,]\d{1,3})?\s*-->\s*\d{1,2}:\d{1,2}")
CUE_INDEX_PATTERN = re.compile(r"^\s*\d+\s*$")
VOICE_TAG_PATTERN = re.compile(r"^<v(?:\.[^\s>]+)*\s+([^>]+)>(.*)$")
MARKUP_TAG_PATTERN = re.compile(r"</?[a-zA-Z][^>]*>")
TIMESTAMP_ONLY_PATTERN = re.compile(r"^\s*[\[(]?\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?[\])]?\s*$")
LEADING_TIMESTAMP_PATTERN = re.compile(r"^\s*[\[(]?\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?[\])]?\s*(?:[-–|]\s*)?")
SPEAKER_TIME_HEADER_PATTERN = re.compile(r"^\s*([^\W\d_][^\n]{0,60}?)\s+[\[(]?\d{1,2}:\d{2}(?::\d{2})?[\])]?\s*$")
GENERIC_SPEAKER_PATTERN = re.compile(
    r"^(speaker|participant|guest|unknown|person|host|interviewer|interviewee|me|you|customer|founder)(\s*[#\d]+)?$",
    flags = re.IGNORECASE
)
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NAME_PARTICLES = {"de", "da", "di", "do", "dos", "van", "von", "der", "den", "le", "la", "du", "del", "bin", "al", "el", "y", "e"}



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
            "interviewer_name_placeholder": "[interviewer]",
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


    def build_interview(
            self,
            utterances: List[Tuple[str, str]],
            interview_identifier: str,
            interviewer_names: List[str],
            segment: str,
            source_name: str,
            role: str = "",
            other_names: Optional[List[str]] = None
    ) -> schemas.Interview:
        """
        Turn speaker turns from any transcript format into a scrubbed interview.

        Every speaker named as the interviewer asks the questions; every other
        speaker counts as the interviewee. All speakers' names, and any other
        names the founder lists, are replaced with placeholders.

        Parameters
        ----------
        utterances : list of tuple of (str, str)
            The speaker name and text of each turn, in order.
        interview_identifier : str
            The interview number shown throughout the analysis.
        interviewer_names : list of str
            The speakers who conducted the interview.
        segment : str
            The customer group the interviewee belongs to.
        source_name : str
            A name for the transcript, used in error messages.
        role : str, optional
            The interviewee's role or job.
        other_names : list of str, optional
            Further names to remove, such as people mentioned in passing.

        Returns
        -------
        Interview
            The interview with numbered, scrubbed turns.

        Raises
        ------
        ValueError
            If the customer group is missing, or the speakers cannot be split
            into an interviewer and at least one interviewee.
        """

        if not segment.strip():
            raise ValueError(f"{source_name}: the customer group is missing.")

        lowered_interviewer_names = {name.strip().lower() for name in interviewer_names if name.strip()}
        speaker_names = list(dict.fromkeys(speaker_name for speaker_name, _ in utterances))
        interviewee_names = [speaker_name for speaker_name in speaker_names if speaker_name.lower() not in lowered_interviewer_names]
        present_interviewer_names = [speaker_name for speaker_name in speaker_names if speaker_name.lower() in lowered_interviewer_names]

        if not present_interviewer_names:
            raise ValueError(f"{source_name}: none of the speakers is marked as the interviewer.")
        if not interviewee_names:
            raise ValueError(f"{source_name}: every speaker is marked as the interviewer, so nobody's answers are left to analyse.")

        # generic labels such as "Speaker 2" are not names, and removing them would delete ordinary words
        interviewee_name_patterns = self.__build_name_patterns(names = [name for name in interviewee_names if not GENERIC_SPEAKER_PATTERN.match(name)])
        interviewer_name_patterns = self.__build_name_patterns(names = [name for name in present_interviewer_names if not GENERIC_SPEAKER_PATTERN.match(name)])
        other_name_patterns = self.__build_name_patterns(names = [name.strip() for name in (other_names or []) if name.strip()])

        turns = []
        redaction_count = 0
        for speaker_name, turn_text in utterances:
            if not turn_text.strip():
                continue
            scrubbed_text, turn_redaction_count = self.scrub_text(
                text = turn_text.strip(),
                interviewee_name_patterns = interviewee_name_patterns,
                other_name_patterns = other_name_patterns,
                interviewer_name_patterns = interviewer_name_patterns
            )
            redaction_count += turn_redaction_count
            turns.append(
                schemas.InterviewTurn(
                    turn_identifier = f"T{len(turns) + 1:02d}",
                    speaker_role = "interviewer" if speaker_name.lower() in lowered_interviewer_names else "interviewee",
                    text = scrubbed_text
                )
            )

        if not any(turn.speaker_role == "interviewee" for turn in turns):
            raise ValueError(f"{source_name}: the interviewee says nothing in this transcript.")

        return schemas.Interview(
            interview_identifier = interview_identifier,
            interviewee_label = self.parser_parameters["interviewee_label_template"].format(interview_identifier = interview_identifier),
            role = role.strip(),
            segment = segment.strip(),
            experience = "",
            location = "",
            interview_date = "",
            source_name = source_name,
            turns = turns,
            redaction_count = redaction_count
        )


    def scrub_text(
            self,
            text: str,
            interviewee_name_patterns: List[re.Pattern],
            other_name_patterns: List[re.Pattern],
            interviewer_name_patterns: Optional[List[re.Pattern]] = None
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
        interviewer_name_patterns : list of re.Pattern, optional
            Patterns for the interviewer's name and its parts.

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

        for name_pattern in interviewer_name_patterns or []:
            text, replacement_count = name_pattern.subn(self.parser_parameters["interviewer_name_placeholder"], text)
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



def is_own_format(transcript_text: str) -> bool:
    """
    Return whether a transcript uses Evidence Ledger's own header format.

    The format has an ``Interview:`` line in a header that ends with a line of
    three dashes.
    """

    lines = transcript_text.replace("\r\n", "\n").split("\n")
    for line_index, line in enumerate(lines):
        if line.strip() == HEADER_SEPARATOR:
            return any(header_line.strip().lower().startswith("interview:") for header_line in lines[:line_index])

    return False



class ConversationReader:

    def __init__(self, reader_parameters: Optional[dict] = None):
        """
        Initialise the reader with its default parameters and any overrides.

        Parameters
        ----------
        reader_parameters : dict, optional
            Overrides for the limits used to recognise speakers and files.
        """

        self.__initialize_variables()
        self.update_reader_parameters(reader_parameters)


    def __initialize_variables(self):

        self.reader_parameters = {
            "maximum_speaker_label_words": 5,
            "maximum_speaker_label_characters": 40,
            "minimum_turns_per_speaker": 2,
            "minimum_turns_for_speaker_check": 6,
            "maximum_word_document_bytes": 20_000_000
        }


    def update_reader_parameters(self, reader_parameters: dict):

        if reader_parameters:
            self.reader_parameters.update(reader_parameters)


    def read_text(self, file_name: str, file_bytes: bytes) -> str:
        """
        Return the plain text of an uploaded transcript file.

        Word documents are read from their XML; every other file is decoded as
        UTF-8, as UTF-16 when it starts with a byte-order mark, or as
        Windows-1252, the most common encoding of older text files.

        Parameters
        ----------
        file_name : str
            The file name, whose extension decides how the file is read.
        file_bytes : bytes
            The raw content.

        Returns
        -------
        str
            The text of the transcript.

        Raises
        ------
        ValueError
            If the file is neither readable text nor a Word document.
        """

        if file_name.lower().endswith(".docx"):
            return self.__read_word_document(file_name = file_name, file_bytes = file_bytes)

        try:
            return file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass

        if file_bytes[:2] in (b"\xff\xfe", b"\xfe\xff"):
            try:
                return file_bytes.decode("utf-16")
            except UnicodeDecodeError:
                pass

        try:
            return file_bytes.decode("cp1252")
        except UnicodeDecodeError:
            raise ValueError(f"{file_name}: the file is not readable text.")


    def read_utterances(self, transcript_text: str) -> Tuple[List[Tuple[str, str]], str]:
        """
        Split a transcript in any supported format into speaker turns.

        Caption files are recognised by their time ranges ("00:01.000 -->
        00:04.000"), exports in the style of Otter and Teams by lines that hold
        only a speaker name and a time, and everything else is read as lines
        of the form "Name: text". Consecutive turns by the same speaker are
        joined.

        Parameters
        ----------
        transcript_text : str
            The text of the transcript.

        Returns
        -------
        tuple of (list of tuple of (str, str), str)
            The speaker and text of each turn, and a short description of the
            format that was recognised.
        """

        lines = transcript_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        speaker_header_count = sum(
            1
            for line in lines
            if SPEAKER_TIME_HEADER_PATTERN.match(line) and self.__looks_like_name(label = SPEAKER_TIME_HEADER_PATTERN.match(line).group(1))
        )

        if any(CUE_TIMING_PATTERN.search(line) for line in lines):
            utterances = self.__read_caption_cues(lines = lines)
            detected_format = "caption file (WebVTT or SRT)"
        elif speaker_header_count >= 2:
            utterances = self.__read_speaker_blocks(lines = lines)
            detected_format = "speaker name with time (Otter, Teams)"
        else:
            utterances = self.__read_speaker_lines(lines = lines)
            detected_format = "speaker name and colon"

        utterances = self.__reattach_rare_speakers(utterances = utterances)
        return self.__join_consecutive_turns(utterances = utterances), detected_format


    def guess_interviewer(self, utterances: List[Tuple[str, str]]) -> Optional[str]:
        """
        Return the speaker who asks the most questions, as a first guess at the interviewer.

        Parameters
        ----------
        utterances : list of tuple of (str, str)
            The speaker and text of each turn.

        Returns
        -------
        str or None
            The speaker's name, or ``None`` if there are no turns.
        """

        question_counts = collections.Counter()
        turn_counts = collections.Counter()
        for speaker_name, turn_text in utterances:
            turn_counts[speaker_name] += 1
            if "?" in turn_text:
                question_counts[speaker_name] += 1

        if not turn_counts:
            return None

        speaker_order = list(dict.fromkeys(speaker_name for speaker_name, _ in utterances))
        return max(
            speaker_order,
            key = lambda speaker_name: (question_counts[speaker_name], question_counts[speaker_name] / turn_counts[speaker_name], -speaker_order.index(speaker_name))
        )


    def __read_word_document(self, file_name: str, file_bytes: bytes) -> str:

        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as document_archive:
                document_information = document_archive.getinfo("word/document.xml")
                # a tiny upload that unpacks to an enormous document is refused before it is read
                if document_information.file_size > self.reader_parameters["maximum_word_document_bytes"]:
                    raise ValueError(f"{file_name}: the Word document is too large.")
                document_xml = document_archive.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError):
            raise ValueError(f"{file_name}: the file is not a Word document (.docx).")

        try:
            document_root = ElementTree.fromstring(document_xml)
        except ElementTree.ParseError:
            raise ValueError(f"{file_name}: the Word document could not be read.")

        paragraph_texts = []
        for paragraph in document_root.iter(f"{WORD_NAMESPACE}p"):
            text_parts = []
            for node in paragraph.iter():
                if node.tag == f"{WORD_NAMESPACE}t":
                    text_parts.append(node.text or "")
                elif node.tag == f"{WORD_NAMESPACE}tab":
                    text_parts.append("\t")
                elif node.tag in (f"{WORD_NAMESPACE}br", f"{WORD_NAMESPACE}cr"):
                    text_parts.append("\n")
            paragraph_texts.append("".join(text_parts))

        return "\n".join(paragraph_texts)


    def __looks_like_speaker(self, label: str) -> bool:

        label = label.strip()
        if not label or len(label) > self.reader_parameters["maximum_speaker_label_characters"]:
            return False
        if GENERIC_SPEAKER_PATTERN.match(label):
            return True

        label_words = label.split()
        is_short = len(label_words) <= self.reader_parameters["maximum_speaker_label_words"]
        has_sentence_ending = label[-1] in ".?!,;"
        has_digit = any(character.isdigit() for character in label)

        return is_short and not has_sentence_ending and not has_digit


    def __looks_like_name(self, label: str) -> bool:

        # a line that stands alone, without a colon, is only taken as a speaker when it is written like a name
        if not self.__looks_like_speaker(label = label):
            return False
        if GENERIC_SPEAKER_PATTERN.match(label.strip()):
            return True

        return all(
            word[0].isupper() or word.lower() in NAME_PARTICLES
            for word in label.split()
        )


    def __read_caption_cues(self, lines: List[str]) -> List[Tuple[str, str]]:

        blocks = []
        current_block = []
        for line in lines + [""]:
            if line.strip():
                current_block.append(line.strip())
            elif current_block:
                blocks.append(current_block)
                current_block = []

        utterances = []
        current_speaker = None
        for block in blocks:
            # the WebVTT header and its note and style blocks carry no speech
            if block[0].upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
                continue

            text_lines = [line for line in block if not CUE_TIMING_PATTERN.search(line) and not CUE_INDEX_PATTERN.match(line)]
            if not text_lines:
                continue

            speaker_name, first_text = self.__split_cue_speaker(first_line = text_lines[0], has_more_lines = len(text_lines) > 1)
            if speaker_name is None:
                # captions often split one person's sentence across cues, so an unlabelled cue continues the last speaker
                speaker_name = current_speaker

            cue_text = " ".join(part for part in [first_text] + text_lines[1:] if part)
            cue_text = MARKUP_TAG_PATTERN.sub("", cue_text).strip()
            if speaker_name is None or not cue_text:
                continue

            current_speaker = speaker_name
            utterances.append((speaker_name, cue_text))

        return utterances


    def __split_cue_speaker(self, first_line: str, has_more_lines: bool) -> Tuple[Optional[str], str]:

        voice_match = VOICE_TAG_PATTERN.match(first_line)
        if voice_match:
            return voice_match.group(1).strip(), voice_match.group(2).strip()

        speaker_match = SPEAKER_PATTERN.match(first_line)
        if speaker_match and self.__looks_like_speaker(label = speaker_match.group(1)):
            return speaker_match.group(1).strip(), speaker_match.group(2).strip()

        # older Teams exports put the speaker's name alone on the line above the text
        if has_more_lines and self.__looks_like_name(label = first_line) and len(first_line.split()) <= 4:
            return first_line.strip(), ""

        return None, first_line


    def __read_speaker_blocks(self, lines: List[str]) -> List[Tuple[str, str]]:

        utterances = []
        current_speaker = None
        current_lines = []

        for line in lines:
            header_match = SPEAKER_TIME_HEADER_PATTERN.match(line)
            if header_match and self.__looks_like_name(label = header_match.group(1)):
                if current_speaker is not None and current_lines:
                    utterances.append((current_speaker, " ".join(current_lines)))
                current_speaker = header_match.group(1).strip()
                current_lines = []
                continue

            stripped_line = line.strip()
            if not stripped_line or TIMESTAMP_ONLY_PATTERN.match(stripped_line):
                continue
            if current_speaker is not None:
                current_lines.append(stripped_line)

        if current_speaker is not None and current_lines:
            utterances.append((current_speaker, " ".join(current_lines)))

        return utterances


    def __read_speaker_lines(self, lines: List[str]) -> List[Tuple[str, str]]:

        utterances = []
        for line in lines:
            if not line.strip() or TIMESTAMP_ONLY_PATTERN.match(line):
                continue

            stripped_line = LEADING_TIMESTAMP_PATTERN.sub("", line).strip()
            speaker_match = SPEAKER_PATTERN.match(stripped_line)
            if speaker_match and self.__looks_like_speaker(label = speaker_match.group(1)):
                utterances.append([speaker_match.group(1).strip(), speaker_match.group(2).strip()])
            elif utterances:
                # a line without a speaker continues the previous turn
                utterances[-1][1] = (utterances[-1][1] + " " + stripped_line).strip()

        return [(speaker_name, turn_text) for speaker_name, turn_text in utterances if turn_text]


    def __reattach_rare_speakers(self, utterances: List[Tuple[str, str]]) -> List[Tuple[str, str]]:

        if len(utterances) < self.reader_parameters["minimum_turns_for_speaker_check"]:
            return utterances

        turn_counts = collections.Counter(speaker_name for speaker_name, _ in utterances)
        frequent_speakers = {speaker_name for speaker_name, turn_count in turn_counts.items() if turn_count >= self.reader_parameters["minimum_turns_per_speaker"]}
        if len(frequent_speakers) < 2:
            return utterances

        # a "speaker" heard only once beside two regular speakers is usually a sentence with a colon, such as "Note: ..."
        reattached_utterances = []
        for speaker_name, turn_text in utterances:
            if speaker_name in frequent_speakers or not reattached_utterances:
                reattached_utterances.append((speaker_name, turn_text))
                continue
            previous_speaker, previous_text = reattached_utterances[-1]
            reattached_utterances[-1] = (previous_speaker, f"{previous_text} {speaker_name}: {turn_text}".strip())

        return reattached_utterances


    def __join_consecutive_turns(self, utterances: List[Tuple[str, str]]) -> List[Tuple[str, str]]:

        joined_utterances = []
        for speaker_name, turn_text in utterances:
            if joined_utterances and joined_utterances[-1][0] == speaker_name:
                joined_utterances[-1] = (speaker_name, f"{joined_utterances[-1][1]} {turn_text}".strip())
            else:
                joined_utterances.append((speaker_name, turn_text.strip()))

        return [(speaker_name, turn_text) for speaker_name, turn_text in joined_utterances if turn_text]
