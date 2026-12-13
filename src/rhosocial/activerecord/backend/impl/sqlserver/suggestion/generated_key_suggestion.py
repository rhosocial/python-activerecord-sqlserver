# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/generated_key_suggestion.py
"""SQL Server's generated-key answer.

SQL Server's database-generated integer key is the column property
``IDENTITY(seed, increment)``. It is a different mechanism from the bare
``AUTO_INCREMENT`` marker and from ``SERIAL``, both of which the engine has no
spelling for, so those preferences are refused by name rather than quietly
replaced. A ``SEQUENCE`` preference is honoured when this version supports
creating the object (SQL Server 2012+), and the answer then asks the caller to
create it and wire its next value into the column default.
"""

from typing import Dict

from ....expression.statements import IdentityClause
from ....suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    accepted_option_values,
    option_reports,
)

__all__ = ["SQLServerGeneratedKeySuggestionMixin"]


class SQLServerGeneratedKeySuggestionMixin:
    """SQL Server's answer for a requested generated-key declaration."""

    def _identity_accepted(self) -> Dict[str, bool]:
        """Probe each identity option the dialect's spelling can express."""
        return {
            "generation": self.supports_identity_generation_always(),
            "start": self.supports_identity_start(),
            "increment": self.supports_identity_increment(),
            "minvalue": self.supports_identity_minvalue(),
            "maxvalue": self.supports_identity_maxvalue(),
            "cycle": self.supports_identity_cycle(),
        }

    def _sequence_accepted(self) -> Dict[str, bool]:
        """Probe each sequence option the dialect's CREATE SEQUENCE accepts."""
        return {
            "start": self.supports_sequence_start(),
            "increment": self.supports_sequence_increment(),
            "minvalue": self.supports_sequence_minvalue(),
            "maxvalue": self.supports_sequence_maxvalue(),
            "cycle": self.supports_sequence_cycle(),
        }

    def _sequence_available(self) -> bool:
        """Whether this version supports creating the sequence object."""
        return self.supports_sequence() and self.supports_create_sequence()

    def _refuse(
        self,
        request: GeneratedKeyRequest,
        alternatives: tuple,
        reason: str,
    ) -> GeneratedKeySuggestion:
        """Answer an unhonourable preference without substituting another."""
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.NONE,
            origin=GeneratedKeyOrigin.ABSENT,
            action=GeneratedKeyAction.UNSUPPORTED,
            options=option_reports(request.options, {}, request.preference.value),
            alternatives=alternatives,
            reason=reason,
        )

    def suggest_generated_key(
        self, request: GeneratedKeyRequest
    ) -> GeneratedKeySuggestion:
        """Answer with the identity clause or name the alternatives."""
        preference = request.preference

        if preference in (
            GeneratedKeyPreference.ANY,
            GeneratedKeyPreference.IDENTITY,
        ):
            accepted = self._identity_accepted()
            return GeneratedKeySuggestion(
                mechanism=GeneratedMechanism.IDENTITY,
                origin=GeneratedKeyOrigin.NATIVE,
                action=GeneratedKeyAction.GENERATE,
                storage_type=request.default_type,
                clause=IdentityClause(
                    self, **accepted_option_values(request.options, accepted)
                ),
                options=option_reports(request.options, accepted, "IDENTITY"),
            )

        if preference == GeneratedKeyPreference.SEQUENCE:
            if not self._sequence_available():
                return self._refuse(
                    request,
                    (GeneratedMechanism.IDENTITY,),
                    "SQL Server has no SEQUENCE object before 2012; use the "
                    "IDENTITY property (IDENTITY) or cancel the generated marker. "
                    "The requested mechanism is never substituted.",
                )
            accepted = self._sequence_accepted()
            options = option_reports(request.options, accepted, "SEQUENCE")
            return GeneratedKeySuggestion(
                mechanism=GeneratedMechanism.SEQUENCE,
                origin=GeneratedKeyOrigin.NATIVE,
                action=GeneratedKeyAction.NO_ACTION,
                options=options,
                sequence=GeneratedKeySequencePlan(
                    create=True,
                    name=None,
                    owned_by=request.owner,
                    options=options,
                ),
            )

        alternatives = [GeneratedMechanism.IDENTITY]
        if self._sequence_available():
            alternatives.append(GeneratedMechanism.SEQUENCE)
        return self._refuse(
            request,
            tuple(alternatives),
            f"SQL Server has no {preference.value} mechanism for a column; use "
            "the IDENTITY property (IDENTITY) or a SEQUENCE-backed default. The "
            "requested mechanism is never substituted.",
        )
