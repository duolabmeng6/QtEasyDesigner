"""Keep image references stable across copy/paste, undo and Save As."""

import os
from copy import deepcopy
from pathlib import Path


def _assets(doc):
    for node in doc.root.walk():
        for key, spec in node.spec.properties.items():
            if spec.kind == "file" and node.props[key]:
                yield node, key, Path(node.props[key])


def resolve_assets(doc, directory):
    """Resolve once on opening a tab. History and clipboard entries keep that base."""
    for node, key, path in _assets(doc):
        if not path.is_absolute():
            node.props[key] = str(directory / path)


def for_directory(doc, directory, source=None):
    """Use relative paths on disk, without changing the active editing session."""
    replacements = {}
    for node, key, path in _assets(doc):
        if not path.is_absolute():
            if source is None or source == directory:
                continue
            path = source / path
        try:
            name = Path(os.path.relpath(path, directory)).as_posix()
        except ValueError:
            # Windows cannot describe a path on a different drive relatively.
            name = str(path)
        if name != node.props[key]:
            replacements[node.id, key] = name
    if not replacements:
        return doc
    copy = deepcopy(doc)
    nodes = copy.nodes()
    for (node_id, key), value in replacements.items():
        nodes[node_id].props[key] = value
    return copy
