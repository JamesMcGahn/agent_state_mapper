from collections import Counter
from ...enums import STATE_MAPPING_COLUMN, TYPO_REFERENCE
from ...models.mapping import TypoMatch, TypoMatchResult
from difflib import SequenceMatcher
import re
import math
from dataclasses import replace


class TypoMatcher:
    AMBIGUITY_TOLERANCE = 0.05
    MIN_CANDIDATE_OCCURRENCES = 3
    MIN_FREQUENCY_RATIO = 3
    NUMERIC_POSSIBLE_COLUMNS = frozenset(
        {
            STATE_MAPPING_COLUMN.PROVIDER_INSTANCE_NAME,
            STATE_MAPPING_COLUMN.INTRADIEM_STATE,
            STATE_MAPPING_COLUMN.AUX_CODE,
        }
    )

    def find_prioritized_match(
        self,
        original: str,
        column: STATE_MAPPING_COLUMN,
        sources: list[tuple[TYPO_REFERENCE, set[str]]],
        csv_occurrences: Counter[str],
    ) -> TypoMatch | None:

        reference_sets = [values for _, values in sources]

        if self._is_known_value(original, *reference_sets):
            return None

        for source, candidates in sources:
            result = self._find_best_match(
                original,
                candidates,
                column,
                source,
            )
            if result.is_ambiguous:
                return None

            if result.match is not None:
                return result.match

        return self._find_csv_match(
            original,
            csv_occurrences,
            column,
        )

    def _find_best_match(
        self,
        original: str,
        candidates: set[str],
        column: STATE_MAPPING_COLUMN,
        source: TYPO_REFERENCE,
    ) -> TypoMatchResult:
        # Exact match to config - normalized
        normalized_candidates: dict[str, str] = {}

        for candidate in sorted(candidates):
            normalized_candidates.setdefault(
                self._normalize_value(candidate),
                candidate,
            )
        norm_original = self._normalize_value(original)
        if norm_original in normalized_candidates:
            return TypoMatchResult(match=None, is_ambiguous=False)

        best_match: TypoMatch | None = None
        second_best_match: TypoMatch | None = None
        sim_original = original
        numeric_aware = column in self.NUMERIC_POSSIBLE_COLUMNS

        if numeric_aware:
            sim_original = self._extract_descriptive_value(sim_original)

        for norm_candidate, candidate in normalized_candidates.items():

            is_eligible = self._is_eligible_candidate(
                norm_original, norm_candidate, column
            )
            if not is_eligible:
                continue

            sim_candidate = candidate
            # if a numeric possible column - get descriptive value only
            if numeric_aware:
                sim_candidate = self._extract_descriptive_value(sim_candidate)

            threshold = self._get_similarity_threshold(sim_original, sim_candidate)
            if threshold is None:
                continue

            similarity = self._calculate_similarity(sim_original, sim_candidate)

            is_separator = self._is_separator_difference(norm_original, norm_candidate)
            is_adjacent = self._is_adjacent_transposition(sim_original, sim_candidate)
            is_threshold = similarity >= threshold

            if not (is_threshold or is_separator or is_adjacent):
                continue

            if best_match is None or similarity > best_match.similarity:
                second_best_match = best_match
                best_match = TypoMatch(original, candidate, similarity, source)
                continue

            if second_best_match is None or similarity > second_best_match.similarity:
                second_best_match = TypoMatch(original, candidate, similarity, source)

        if best_match is None or second_best_match is None:
            return TypoMatchResult(match=best_match, is_ambiguous=False)

        if math.isclose(
            best_match.similarity,
            second_best_match.similarity,
            abs_tol=self.AMBIGUITY_TOLERANCE,
            rel_tol=0.0,
        ):
            return TypoMatchResult(match=None, is_ambiguous=True)

        return TypoMatchResult(match=best_match, is_ambiguous=False)

    def _find_csv_match(
        self, original: str, occurrences: Counter[str], column: STATE_MAPPING_COLUMN
    ) -> TypoMatch | None:
        freq_candidates = self._get_frequency_candidates(original, occurrences)
        if not freq_candidates:
            return None
        result = self._find_best_match(
            original, freq_candidates, column, TYPO_REFERENCE.CSV
        )
        if result.match is None:
            return None
        return replace(
            result.match,
            occurrences=occurrences[result.match.suggested_value],
        )

    def _get_frequency_candidates(
        self, original: str, occurrences: Counter[str]
    ) -> set[str]:
        original_count = occurrences.get(original)

        if original_count is None:
            return set()

        minimum_count = max(
            self.MIN_CANDIDATE_OCCURRENCES,
            original_count * self.MIN_FREQUENCY_RATIO,
        )
        norm_original = self._normalize_value(original)

        return {
            candidate
            for candidate, count in occurrences.items()
            if count >= minimum_count
            and self._normalize_value(candidate) != norm_original
        }

    def _is_known_value(self, original: str, *references: set[str]) -> bool:
        norm_original = self._normalize_value(original)
        full_set = set().union(*references)
        for ref in full_set:
            norm_candidate = self._normalize_value(ref)
            if norm_candidate == norm_original:
                return True

        return False

    def _is_eligible_candidate(
        self, original: str, candidate: str, column: STATE_MAPPING_COLUMN
    ) -> bool:
        norm_original = self._normalize_value(original)
        norm_candidate = self._normalize_value(candidate)

        if not norm_candidate or not norm_original:
            return False

        if norm_original == norm_candidate:
            return False

        match column:
            case x if x in self.NUMERIC_POSSIBLE_COLUMNS:

                if column in (
                    STATE_MAPPING_COLUMN.INTRADIEM_STATE,
                    STATE_MAPPING_COLUMN.AUX_CODE,
                ):
                    if norm_original.isdigit() or norm_candidate.isdigit():
                        return False

                original_numbers = re.findall(r"\d+", norm_original)
                candidate_numbers = re.findall(r"\d+", norm_candidate)
                return candidate_numbers == original_numbers

            case STATE_MAPPING_COLUMN.IS_ON_CALL_STATE:
                return False

            case _:
                return True

    def _normalize_value(self, value: str) -> str:
        if not isinstance(value, str):
            raise TypeError("value must be type str")
        return value.strip().casefold()

    def _calculate_similarity(self, original: str, candidate: str) -> float:
        norm_original = self._normalize_value(original)
        norm_candidate = self._normalize_value(candidate)
        result = SequenceMatcher(None, norm_original, norm_candidate, autojunk=False)
        return result.ratio()

    def _get_similarity_threshold(self, original: str, candidate: str) -> float | None:
        norm_original = self._normalize_value(original)
        norm_candidate = self._normalize_value(candidate)

        char_count_original = self._get_descriptive_length(norm_original)
        char_count_candidate = self._get_descriptive_length(norm_candidate)
        str_length = min(char_count_original, char_count_candidate)

        match str_length:
            case x if x >= 10:
                return 0.90
            case x if x >= 4:
                return 0.85
            case _:
                return None

    def _get_descriptive_length(self, value: str) -> int:
        return sum(char.isalpha() for char in value)

    def _extract_descriptive_value(self, value: str) -> str:
        return re.sub(r"\d+", " ", value).strip()

    def _is_separator_difference(self, original: str, candidate: str) -> bool:
        norm_original = self._normalize_value(original)
        norm_candidate = self._normalize_value(candidate)

        if norm_candidate == norm_original:
            return False

        original_no_sep = re.sub(r"[ _-]+", "", norm_original)
        candidate_no_sep = re.sub(r"[ _-]+", "", norm_candidate)

        if not original_no_sep or not candidate_no_sep:
            return False

        return original_no_sep == candidate_no_sep

    def _is_adjacent_transposition(self, original: str, candidate: str) -> bool:
        norm_original = self._normalize_value(original)
        norm_candidate = self._normalize_value(candidate)
        if len(norm_original) != len(norm_candidate):
            return False
        index_differences = []
        for index, (left, right) in enumerate(
            zip(norm_original, norm_candidate, strict=True)
        ):
            if left != right:
                index_differences.append(index)

        if len(index_differences) != 2:
            return False

        first, second = index_differences

        return (
            second == first + 1
            and norm_original[first] == norm_candidate[second]
            and norm_original[second] == norm_candidate[first]
        )
