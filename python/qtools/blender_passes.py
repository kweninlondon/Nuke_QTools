"""Discover Blender view layers without importing Nuke or Qt."""
import re


def discover(channels):
    layers = sorted({channel.rsplit('.', 1)[0] for channel in channels})
    # Combined identifies the boundary even when view names contain underscores.
    views = {layer.rsplit('_', 1)[0] for layer in layers
             if layer.lower().endswith(('_combined', '_combine'))}
    result = {}
    for layer in layers:
        matches = [view for view in views if layer.startswith(view + '_')]
        if not matches:
            continue
        view = max(matches, key=len)
        aov = layer[len(view) + 1:]
        # Blender uses Crypto; tolerate the Cypto spelling in older renders.
        aov = re.sub(r'((?:Crypto|Cypto)(?:Material|Object|Asset))\d+$', r'\1', aov)
        result.setdefault(view, {}).setdefault(aov, []).append(layer)
    return dict(sorted(result.items(), key=lambda item: (
        0 if item[0].lower() == 'main' else
        1 if item[0].lower() == 'view_default' else 2, item[0].lower())))


def default_rgba(passes):
    return next((name for name in passes if name.lower() in ('combined', 'combine')),
                next(iter(passes)))


def keep_layers(passes, selected):
    return ['rgba'] + [layer for aov in selected for layer in passes[aov]]


def has_crypto(selected):
    return any(re.search(r'(?:crypto|cypto)(?:material|object|asset)', aov, re.I)
               for aov in selected)


def rgba_mappings(channels, layer):
    """Map RGB/vector/scalar passes explicitly; missing alpha is opaque."""
    components = [channel.rsplit('.', 1)[1] for channel in channels
                  if channel.rsplit('.', 1)[0] == layer]
    by_lower = {component.lower(): component for component in components}
    mappings = []
    for index, target in enumerate(('red', 'green', 'blue', 'alpha')):
        aliases = (('red', 'r', 'x', 'u'), ('green', 'g', 'y', 'v'),
                   ('blue', 'b', 'z'), ('alpha', 'a'))[index]
        component = next((by_lower[key] for key in aliases if key in by_lower), None)
        if index < 3 and len(components) == 1:
            component = components[0]
        source = layer + '.' + component if component else ('white' if index == 3 else 'black')
        mappings.append((0 if component else -1, source, 'rgba.' + target))
    return mappings
