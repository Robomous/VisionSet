# usage: from visionset.mcp import preprocessing
"""Pre-processing recipe tools: create, list, read, update, delete, and the augmentation catalog.

A recipe is a project resource an agent creates once and names on
``export_release`` and ``check_export``; the export keeps the spec by value, so
nothing an agent does to a recipe afterwards changes an export that already ran.
That is what makes ``update_preprocessing_recipe`` safe to offer: replacing a
spec, or renaming, touches the stored value and never a past export, and the
five tools are the same five operations REST and the CLI offer, so an agent
edits the recipe a person named rather than leaving a near-duplicate beside
it. ``delete_preprocessing_recipe`` is offered only under
``--allow-destructive``, with ``confirm``, on the terms every other delete
follows — a recipe is small, but it is shared, named work.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import ConfigDict, Field, StrictBool, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.kernel.domain import RecipeSpec, augment_operations, recipe_presets
from visionset.kernel.errors import ConfirmationRequired
from visionset.kernel.services import (
    PreprocessingRecipeService,
    ProjectService,
)
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes


@with_config(ConfigDict(extra="forbid"))
class RecipeDeleted(TypedDict):
    deleted: shapes.PreprocessingRecipe


NameRef = Annotated[
    str,
    Field(
        description=(
            "The recipe's name: lowercase letters, digits, dots, hyphens and underscores, "
            "unique within the project."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""


def list_augmentation_operations() -> shapes.Page[shapes.AugmentOperation]:
    """List every augmentation a recipe step can name, once per registered version.

    `op` and `version` are what an `augment` step takes, and `parameters` are
    what its `amount` and `params` accept: each with its kind, default and
    range, and `inert` when the operation never reads it. `geometries`,
    `tasks` and `modalities` are what the operation can serve; anything not
    listed is refused. Whether a recipe can run over one release is
    `assess_recipe`'s answer, judged by the same registry.
    """
    return wire.page([wire.augment_operation(one) for one in augment_operations()])


def list_recipe_presets() -> shapes.Page[shapes.RecipePreset]:
    """List the ready-made recipes a draft can start from, and the tasks and label kinds each serves.

    Each `spec` is an ordinary recipe built from `list_augmentation_operations`:
    pass it to `create_preprocessing_recipe`, edited or not. No preset balances
    classes; add `balance` to the spec to ask for it.
    """
    return wire.page([wire.recipe_preset(one) for one in recipe_presets()])


def create_preprocessing_recipe(
    project: ProjectRef,
    name: NameRef,
    spec: Annotated[
        RecipeSpec,
        Field(
            description=(
                "What the recipe does. `steps` is a list of `{kind: 'resize', strategy: "
                "'letterbox'|'stretch'|'fill'|'center_crop', width, height, pad_value?}` "
                "(at most one, first) and "
                "`{kind: 'augment', op, amount?, version?, params?}` (each op at most once; "
                "`op`, `version` and `params` as `list_augmentation_operations` declares "
                "them); `variants_per_asset` "
                "(0 to 8) is how many augmented variants each train-fold image gets and "
                "requires an augment step; `balance`, `{policy: 'uniform'|'class_target', "
                "targets?: {class: label count}, max_variants?}`, plans variants per image "
                "toward class counts instead, `variants_per_asset` then being the most one "
                "image gets; `target` "
                "records which export target's hints the recipe was written from. "
                "`list_recipe_presets` holds ready-made specs to start from."
            )
        ),
    ],
) -> shapes.PreprocessingRecipe:
    """Store a named pre-processing recipe on a project, for `export_release` to apply.

    A recipe resizes every exported image and, with `variants_per_asset` above
    0, writes augmented variants of the train-fold images beside their sources.
    Read `list_export_targets` first: each target's `hints` say what its trainer
    expects — a recommended size and strategy, whether the trainer resizes on
    its own, and whether augmentation is the ordinary practice — and `target`
    records which one this recipe was written from.

    Refuses a name the project already uses, a name that is not a slug, and a
    spec that breaks the grammar: at most one resize step and it comes first,
    an augment step needs `variants_per_asset` of at least 1, and variants need
    at least one augment step. Augmentation runs on the train fold only, so an
    augmenting recipe can be exported only from a release published with a
    split.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        recipes = PreprocessingRecipeService(workspace)
        created = recipes.create(resolved.id, name, spec)
        used_by = recipes.usage(resolved.id).get(created.name)
    return wire.preprocessing_recipe(created, used_by=used_by)


def get_preprocessing_recipe(project: ProjectRef, name: NameRef) -> shapes.PreprocessingRecipe:
    """Read one pre-processing recipe by name, with its whole spec.

    The same row `list_preprocessing_recipes` shows, addressed by the name
    `export_release` and `check_export` take as `recipe`. An unknown project or
    recipe is reported as missing.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        recipes = PreprocessingRecipeService(workspace)
        found = recipes.get(resolved.id, name)
        used_by = recipes.usage(resolved.id).get(found.name)
    return wire.preprocessing_recipe(found, used_by=used_by)


def update_preprocessing_recipe(
    project: ProjectRef,
    name: NameRef,
    spec: Annotated[
        RecipeSpec,
        Field(description="The whole spec, replaced. Same shape as on create."),
    ],
    new_name: Annotated[
        str | None,
        Field(description="Rename the recipe. Omit to keep its name."),
    ] = None,
) -> shapes.PreprocessingRecipe:
    """Replace a pre-processing recipe's spec whole, and rename it when `new_name` is given.

    Whole-value: the spec is one value with cross-field rules, so there is no
    field-at-a-time edit; send every step. Nothing downstream moves — an export
    that already ran kept its own copy of the spec, so editing changes only
    what the next export with this name applies. Refuses an unknown project or
    recipe, a `new_name` another recipe of the project already uses, a
    `new_name` that is not a slug, and a spec that breaks the grammar
    `create_preprocessing_recipe` describes.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        recipes = PreprocessingRecipeService(workspace)
        updated = recipes.update(resolved.id, name, spec=spec, new_name=new_name)
        used_by = recipes.usage(resolved.id).get(updated.name)
    return wire.preprocessing_recipe(updated, used_by=used_by)


def list_preprocessing_recipes(project: ProjectRef) -> shapes.Page[shapes.PreprocessingRecipe]:
    """List a project's pre-processing recipes, oldest first, each with its whole spec.

    `name` is exactly what `export_release` and `check_export` take as `recipe`.
    The spec is the value an export snapshots; an export that already ran keeps
    the spec it ran with whatever happens to the recipe afterwards. `used_by`
    counts the succeeded queued exports whose snapshot carries this name, with
    the newest one's release tag, target and format; null when there are none.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        recipes = PreprocessingRecipeService(workspace)
        found = recipes.list(resolved.id)
        usage = recipes.usage(resolved.id)
    return wire.page([wire.preprocessing_recipe(one, used_by=usage.get(one.name)) for one in found])


def delete_preprocessing_recipe(
    project: ProjectRef,
    name: NameRef,
    confirm: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to actually delete. False returns a refusal and changes nothing."
            )
        ),
    ] = False,
) -> RecipeDeleted:
    """Delete a pre-processing recipe. Destructive; requires `confirm=true`.

    Removes the named recipe and nothing else: every export that used it kept
    its own copy of the spec, and their reports still name it. Called without
    `confirm=true` it changes nothing and tells you so. An unknown project or
    recipe is reported as missing whether or not `confirm` was passed.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        recipes = PreprocessingRecipeService(workspace)
        if not confirm:
            stored = recipes.get(resolved.id, name)
            raise ConfirmationRequired(
                f"deleting recipe {stored.name!r} needs confirm=true; nothing was changed"
            )
        removed = recipes.delete(resolved.id, name)
        used_by = recipes.usage(resolved.id).get(removed.name)
    return {"deleted": wire.preprocessing_recipe(removed, used_by=used_by)}
