# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/generated_key_suggestion.py
"""SQL Server's generated-key answer.

SQL Server's database-generated integer key is the column property
``IDENTITY(seed, increment)``. It is a different mechanism from the bare
``AUTO_INCREMENT`` marker and from ``SERIAL``, both of which the engine has no
spelling for, so those preferences are refused by name rather than quietly
replaced. A ``SEQUENCE`` preference is honoured when this version supports
creating the object (SQL Server 2012+), and the answer then asks the caller to
create it and wire its next value into the column default.

The answer is a value, never an exception: an unavailable mechanism becomes a
``refused`` answer whose alternatives are the mechanisms this dialect really
offers. ``default_type`` is inspected, never formatted -- the identity property
needs the column's storage, not its SQL text.
"""

from dataclasses import replace
from typing import Dict

from ....expression.statements import IdentityClause
from ....suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    SuggestionAnswerStatus,
    accepted_option_values,
    option_reports,
)
from ....suggestion.definitions.property import suggestion_property_reports

__all__ = ["SQLServerGeneratedKeySuggestionMixin"]


class SQLServerGeneratedKeySuggestionMixin:
    """SQL Server's answer for a requested generated-key declaration."""

    def _identity_accepted(self) -> Dict[GeneratedKeyOption, bool]:
        """Probe each identity option the dialect's spelling can express."""
        return {
            GeneratedKeyOption.GENERATION: self.supports_identity_generation_always(),
            GeneratedKeyOption.START: self.supports_identity_start(),
            GeneratedKeyOption.INCREMENT: self.supports_identity_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_identity_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_identity_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_identity_cycle(),
        }

    def _sequence_accepted(self) -> Dict[GeneratedKeyOption, bool]:
        """Probe each sequence option the dialect's CREATE SEQUENCE accepts."""
        return {
            GeneratedKeyOption.START: self.supports_sequence_start(),
            GeneratedKeyOption.INCREMENT: self.supports_sequence_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_sequence_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_sequence_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_sequence_cycle(),
        }

    def _sequence_available(self) -> bool:
        """Whether this version supports creating the sequence object."""
        return self.supports_sequence() and self.supports_create_sequence()

    def _identity_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """The identity property with every requested option probed."""
        accepted = self._identity_accepted()
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.IDENTITY,
            GeneratedKeyOrigin.NATIVE,
            GeneratedKeyAction.GENERATE,
            storage_type=request.default_type,
            clause=IdentityClause(
                self, **accepted_option_values(request.options, accepted)
            ),
            options=option_reports(request.options, accepted, "IDENTITY"),
        )

    def _sequence_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """A sequence recipe: create the object, then default the column to it."""
        accepted = self._sequence_accepted()
        options = option_reports(request.options, accepted, "SEQUENCE")
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.SEQUENCE,
            GeneratedKeyOrigin.NATIVE,
            GeneratedKeyAction.NO_ACTION,
            options=options,
            sequence=GeneratedKeySequencePlan(
                create=True,
                name=None,
                schema=request.namespace,
                # SQL Server's CREATE SEQUENCE has no OWNED BY clause, so the
                # plan does not claim an ownership the server cannot express.
                owned_by=request.owner if self.supports_sequence_owned_by() else None,
                options=options,
            ),
        )

    def _generated_key_reports(self, request: GeneratedKeyRequest, answer: GeneratedKeySuggestion):
        """One report per requested property, from the answer that was chosen."""
        honoured = []
        reasons = {}
        for property_ in request.requested:
            if property_ is GeneratedKeyProperty.PREFERENCE:
                if answer.status is SuggestionAnswerStatus.SATISFIED and (
                    request.preference is GeneratedKeyPreference.ANY
                    or answer.mechanism.value == request.preference.value
                ):
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = "the requested mechanism was not used"
            elif property_ is GeneratedKeyProperty.OPTIONS:
                if answer.status is SuggestionAnswerStatus.SATISFIED and all(
                    report.honoured for report in answer.options
                ):
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = (
                        "no mechanism was chosen, or one requested option cannot "
                        "be expressed"
                    )
            elif property_ is GeneratedKeyProperty.SEQUENCE:
                if answer.sequence is not None:
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = "the answer needs no sequence object"
            else:  # STORAGE_TYPE
                if answer.storage_type is not None:
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = (
                        "the answer keeps the column's declared storage type"
                    )
        return suggestion_property_reports(
            [property_.value for property_ in request.requested], honoured, reasons
        )

    def _generated_key_finish(
        self, request: GeneratedKeyRequest, answer: GeneratedKeySuggestion
    ) -> GeneratedKeySuggestion:
        """Attach the property reports the answer implies."""
        return replace(answer, property_reports=self._generated_key_reports(request, answer))

    def suggest_generated_key(
        self, request: GeneratedKeyRequest
    ) -> GeneratedKeySuggestion:
        """Answer with the identity clause or name the alternatives."""
        preference = request.preference

        if preference is GeneratedKeyPreference.ANY:
            if self.supports_identity_column():
                return self._generated_key_finish(request, self._identity_answer(request))
            if self._sequence_available():
                return self._generated_key_finish(request, self._sequence_answer(request))
            if request.declared:
                return self._generated_key_finish(
                    request,
                    GeneratedKeySuggestion.refused(
                        alternatives=(GeneratedMechanism.CLIENT,),
                        reason=(
                            "SQL Server cannot generate this key here; supply it "
                            "from the client instead."
                        ),
                        options=option_reports(request.options, {}, "NO_ACTION"),
                    ),
                )
            return self._generated_key_finish(
                request,
                GeneratedKeySuggestion.no_action(
                    reason="no generated-key mechanism is available on this server",
                    options=option_reports(request.options, {}, "NO_ACTION"),
                ),
            )

        if preference is GeneratedKeyPreference.IDENTITY:
            if self.supports_identity_column():
                return self._generated_key_finish(request, self._identity_answer(request))
            alternatives = (
                (GeneratedMechanism.SEQUENCE,)
                if self._sequence_available()
                else (GeneratedMechanism.CLIENT,)
            )
            return self._generated_key_finish(
                request,
                GeneratedKeySuggestion.refused(
                    alternatives=alternatives,
                    reason=(
                        "this SQL Server cannot express the IDENTITY property; "
                        "use the named alternative. The requested mechanism is "
                        "never substituted."
                    ),
                    options=option_reports(request.options, {}, "IDENTITY"),
                ),
            )

        if preference is GeneratedKeyPreference.SEQUENCE:
            if self._sequence_available():
                return self._generated_key_finish(request, self._sequence_answer(request))
            return self._generated_key_finish(
                request,
                GeneratedKeySuggestion.refused(
                    alternatives=(GeneratedMechanism.IDENTITY,),
                    reason=(
                        "SQL Server has no SEQUENCE object before 2012; use the "
                        "IDENTITY property (IDENTITY) or cancel the generated marker. "
                        "The requested mechanism is never substituted."
                    ),
                    options=option_reports(request.options, {}, "SEQUENCE"),
                ),
            )

        alternatives = []
        if self.supports_identity_column():
            alternatives.append(GeneratedMechanism.IDENTITY)
        if self._sequence_available():
            alternatives.append(GeneratedMechanism.SEQUENCE)
        if not alternatives:
            alternatives.append(GeneratedMechanism.CLIENT)
        return self._generated_key_finish(
            request,
            GeneratedKeySuggestion.refused(
                alternatives=tuple(alternatives),
                reason=(
                    f"SQL Server has no {preference.value} mechanism for a column; "
                    "use the named alternative. The requested mechanism is never "
                    "substituted."
                ),
                options=option_reports(request.options, {}, preference.value),
            ),
        )
