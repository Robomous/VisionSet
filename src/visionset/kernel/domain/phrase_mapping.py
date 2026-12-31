# usage: from visionset.kernel.domain import phrase_classes
"""Which class an open-vocabulary phrase is asked for, held to the pinned schema.

A text-prompted model answers under the phrase it was asked, so a phrase that is
not a class's own name needs an explicit statement of the class it stands for.
Every class asked keeps its own name unless a phrase is given for it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from visionset.kernel.domain.schema import AnnotationSchema
from visionset.kernel.errors import GeometryNotProduced, LabelClassNotInSchema, UnsupportedPrompt


def phrase_classes(
    phrases: Mapping[str, str], schema: AnnotationSchema, asked: Sequence[str]
) -> dict[str, str]:
    """Each phrase to send, to the class it is asked for.

    ``phrases`` maps a phrase to a class of ``schema``; ``asked`` is the classes a
    run asks, in order. A class asked with no phrase is asked under its own name.
    Phrases are compared stripped and casefolded, as the answer is matched; of two
    that read the same, the first is sent.

    Raises:
        LabelClassNotInSchema: a phrase names a class ``schema`` does not declare.
        GeometryNotProduced: a phrase names a declared class the run does not ask.
        UnsupportedPrompt: a phrase is blank, or two phrases that read the same
            name different classes.
    """
    declared = {one.name for one in schema.classes}
    asking = set(asked)
    for phrase, label_class in phrases.items():
        if not phrase.strip():
            raise UnsupportedPrompt(f"a phrase for class {label_class!r} is blank; name it")
        if label_class not in declared:
            raise LabelClassNotInSchema(
                f"the phrase {phrase!r} names class {label_class!r}, which schema version "
                f"{schema.version} does not declare"
            )
        if label_class not in asking:
            raise GeometryNotProduced(
                f"the phrase {phrase!r} names class {label_class!r}, which this run does not "
                "ask: it admits none of the shapes the run writes, or the classes asked for "
                "leave it out"
            )
    mapped = set(phrases.values())
    pairs = [
        *((phrase.strip(), label_class) for phrase, label_class in phrases.items()),
        *((name, name) for name in asked if name not in mapped),
    ]
    seen: dict[str, str] = {}
    result: dict[str, str] = {}
    for phrase, label_class in pairs:
        key = phrase.casefold()
        if key in seen:
            if seen[key] != label_class:
                raise UnsupportedPrompt(
                    f"the phrase {phrase!r} would answer as both {seen[key]!r} and "
                    f"{label_class!r}; give each class a phrase of its own"
                )
            continue
        seen[key] = label_class
        result[phrase] = label_class
    return result
