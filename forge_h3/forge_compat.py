"""Forge-facing API adapter. The private Comfy runtime is not imported here."""
from __future__ import annotations

COMFY_PRESETS = {'h3': 'H3 Video', 'h3_image': 'H3 Image', 'comfy_anima': 'ANIMA'}
LEGACY_REGISTRIES = ('SAMPLERS', 'SCHEDULERS', 'STEPS', 'CFG', 'SHIFT')


def preset_api(presets=None):
    if presets is None:
        try:
            from modules_forge import presets
        except ImportError:
            return 'unsupported'
    if callable(getattr(presets, 'register_arch', None)) and callable(getattr(presets, 'load_presets', None)):
        return 'json'
    if hasattr(presets, 'PresetArch') and callable(getattr(presets, 'register', None)) and all(hasattr(presets, k) for k in LEGACY_REGISTRIES):
        return 'legacy'
    return 'unsupported'


def disabled_arches(shared):
    values = getattr(getattr(shared, 'cmd_opts', None), 'disable_preset', ()) or ()
    if isinstance(values, str):
        values = values.split()
    return set(values)


def preset_definition(name):
    # The identifier stays stable across the two Forge APIs and in the JS bridge.
    sampler, scheduler, steps, cfg, shift = {
        'h3': ('res_multistep', 'simple', 20, 1.0, 12.0),
        'h3_image': ('euler', 'simple', 6, 1.0, 3.0),
        'comfy_anima': ('er_sde', 'beta', 32, 4.0, 3.0),
    }[name]
    sample = dict(sampler=sampler, scheduler=scheduler, step=steps, cfg=cfg,
                  width=0, height=0, batch_size=1, shift=shift)
    # H3 frame controls are managed by Comfy Neo, not the native FPS grid.
    return dict(name=name, arch=name, t2i=dict(sample), i2i=dict(sample),
                hr=dict(sample, sampler='Use same sampler', scheduler='Use same scheduler'),
                shift=True, fps=0)


def register_json_presets(presets=None, shared=None):
    if presets is None:
        from modules_forge import presets
    if shared is None:
        from modules import shared
    if preset_api(presets) != 'json':
        return
    disabled = disabled_arches(shared)
    known = set(presets.PresetArch.choices())
    for name in COMFY_PRESETS:
        if name in disabled or (name == 'comfy_anima' and 'anima' in disabled):
            continue
        if name in known:
            # Idempotent across repeated Settings callbacks. Do not overwrite another extension.
            continue
        presets.register_arch(name, preset_definition(name))
        known.add(name)
    print('[Comfy Neo] JSON preset API: registered private architectures')


def preset_choices(shared, preset_names=None, main_entry=None, presets=None):
    disabled = disabled_arches(shared)
    registered = None
    if preset_names is None:
        if presets is None:
            from modules_forge import presets
        if preset_api(presets) == 'json':
            if main_entry is None:
                from modules_forge import main_entry
            registered = getattr(main_entry, 'ALL_PRESETS', None)
            if not isinstance(registered, dict):
                raise RuntimeError('Forge has not loaded its JSON presets yet')
            preset_names = list(registered)
        else:
            preset_names = presets.PresetArch.choices()
    def arch(name):
        if registered is None:
            return name
        p = registered.get(name)
        return getattr(p, 'arch', name)
    # Native JSON preset names are display names, NOT architecture IDs.
    forge = [n for n in preset_names if arch(n) not in COMFY_PRESETS and arch(n) not in disabled]
    if getattr(shared.cmd_opts, 'sort_preset', False):
        forge.sort()
    comfy = [(label, name) for name, label in COMFY_PRESETS.items()
             if name in preset_names and name not in disabled
             and (name != 'comfy_anima' or 'anima' not in disabled)]
    return forge, comfy


def saved_sampling(name, mode, field, fallback, opts=None, main_entry=None, presets=None):
    # Preserve the JSON preset's saved value instead of consulting obsolete Settings keys.
    if presets is None:
        try:
            from modules_forge import presets
        except ImportError:
            presets = None
    if presets is not None and preset_api(presets) == 'json':
        if main_entry is None:
            from modules_forge import main_entry
        p = getattr(main_entry, 'ALL_PRESETS', {}).get(name)
        sample = getattr(p, mode, None)
        value = getattr(sample, field, None)
        return fallback if value is None else value
    return getattr(opts, f'{name}_{mode}_{field}', fallback)


def native_video(name):
    from modules_forge import presets
    old = getattr(presets, 'is_video', None)
    if callable(old):
        return old(name)
    from modules_forge import main_entry
    p = getattr(main_entry, 'ALL_PRESETS', {}).get(name)
    if p is None:
        return 0
    default = getattr(main_entry, 'DEFAULTS', {}).get(p.arch, p)
    return getattr(p, 'fps', 0) or getattr(default, 'fps', 0) or 0


# Output contracts observed in the legacy and JSON Forge callbacks.
BASE = ('checkpoint', 'vae', 'dtype', 'steps_t2i', 'steps_hr', 'steps_i2i')
END = ('cfg_t2i', 'cfg_hr', 'cfg_i2i', 'dcfg_t2i', 'dcfg_hr', 'dcfg_i2i', 'batch_t2i', 'batch_i2i')
LAYOUT22 = BASE + ('sampler_t2i', 'sampler_i2i', 'scheduler_t2i', 'scheduler_i2i',
                   'width_t2i', 'width_i2i', 'height_t2i', 'height_i2i') + END
LAYOUT26 = BASE + ('sampler_t2i', 'sampler_hr', 'sampler_i2i', 'scheduler_t2i', 'scheduler_hr', 'scheduler_i2i',
                   'width_t2i', 'width_hr', 'width_i2i', 'height_t2i', 'height_hr', 'height_i2i') + END
COMPONENT_KEYS = {
    'steps_t2i': ('txt2img', 'Steps'), 'steps_hr': ('txt2img', 'Hires steps'), 'steps_i2i': ('img2img', 'Steps'),
    'sampler_t2i': ('txt2img', 'sampler_name'), 'sampler_hr': ('txt2img', 'hr_sampler_name'), 'sampler_i2i': ('img2img', 'sampler_name'),
    'scheduler_t2i': ('txt2img', 'scheduler'), 'scheduler_hr': ('txt2img', 'hr_scheduler'), 'scheduler_i2i': ('img2img', 'scheduler'),
    'width_t2i': ('txt2img', 'Size-1'), 'width_hr': ('txt2img', 'hr_resize_x'), 'width_i2i': ('img2img', 'Size-1'),
    'height_t2i': ('txt2img', 'Size-2'), 'height_hr': ('txt2img', 'hr_resize_y'), 'height_i2i': ('img2img', 'Size-2'),
    'cfg_t2i': ('txt2img', 'CFG scale'), 'cfg_hr': ('txt2img', 'Hires CFG Scale'), 'cfg_i2i': ('img2img', 'CFG scale'),
    'dcfg_t2i': ('txt2img', 'Distilled CFG Scale'), 'dcfg_hr': ('txt2img', 'Hires Distilled CFG Scale'), 'dcfg_i2i': ('img2img', 'Distilled CFG Scale'),
    'batch_t2i': ('txt2img', 'Batch size'), 'batch_i2i': ('img2img', 'Batch size'),
}


def output_layout(main_entry):
    # Detect the actual output contract instead of guessing from a version string.
    import ast
    import inspect
    import textwrap
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(inspect.unwrap(main_entry.forge_main_entry))))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'output_targets' for t in node.targets):
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    count = len(node.value.elts)
                    if count == 22:
                        return LAYOUT22
                    if count == 26:
                        return LAYOUT26
                    raise RuntimeError(f'Unsupported Forge preset output contract: {count} fields')
    except (OSError, TypeError, SyntaxError):
        pass
    return LAYOUT26 if preset_api() == 'json' else LAYOUT22


def native_controls(main_entry):
    layout = output_layout(main_entry)
    controls = []
    for key in layout:
        if key in ('checkpoint', 'vae', 'dtype'):
            control = getattr(main_entry, {'checkpoint': 'ui_checkpoint', 'vae': 'ui_vae', 'dtype': 'ui_forge_unet_dtype'}[key], None)
        else:
            control = main_entry.get_a1111_ui_component(*COMPONENT_KEYS[key])
        if control is None:
            raise RuntimeError(f'Forge preset UI control unavailable: {key}')
        controls.append(control)
    return controls


def layout_for_count(count):
    if count == 22:
        return LAYOUT22
    if count == 26:
        return LAYOUT26
    raise RuntimeError(f'Unsupported Forge preset callback output count: {count}')


def sampling_indices(count):
    layout = layout_for_count(count)
    return tuple(i for i, key in enumerate(layout) if key.startswith(('sampler_', 'scheduler_')) and not key.endswith('_hr'))


def apply_sampler_lists(preset, updates, originals, shared):
    import gradio as gr
    from .comfy_sampler_ui import (available_choices, normalized_sampler, normalized_scheduler,
        h3_choices, PIKA_SCHEDULE, PIKA_LABEL, PH3_SCHEDULE, PH3_LABEL)
    updates = list(updates)
    layout = layout_for_count(len(updates))
    indices = sampling_indices(len(updates))
    if preset not in COMFY_PRESETS:
        for i in indices:
            old = updates[i]
            # Preserve other attributes and skip semantics returned by native Forge.
            changes = dict(old) if isinstance(old, dict) else {'value': old}
            changes.pop('__type__', None)
            changes['choices'] = originals[i]
            updates[i] = gr.update(**changes)
        return updates
    try:
        samplers, schedulers = available_choices()
    except (OSError, SyntaxError, ValueError):
        from .comfy_sampler_ui import FALLBACK_SAMPLERS, FALLBACK_SCHEDULERS
        samplers, schedulers = list(FALLBACK_SAMPLERS), list(FALLBACK_SCHEDULERS)
    samplers, schedulers = list(samplers), list(schedulers)
    if preset == 'h3':
        samplers, schedulers = h3_choices(samplers, schedulers)
    if preset == 'h3_image' and PH3_SCHEDULE not in schedulers:
        schedulers.append(PH3_SCHEDULE)
    choice_s = [(x, x) for x in samplers]
    choice_c = [(PIKA_LABEL if x == PIKA_SCHEDULE else PH3_LABEL if x == PH3_SCHEDULE else x, x) for x in schedulers]
    for i in indices:
        field, mode = layout[i].split('_', 1)
        is_sampler = field == 'sampler'
        choices = choice_s if is_sampler else choice_c
        default = ('res_multistep' if preset == 'h3' else 'euler' if preset == 'h3_image' else 'er_sde') if is_sampler else ('beta' if preset == 'comfy_anima' else 'simple')
        native_value = updates[i].get('value') if isinstance(updates[i], dict) else updates[i]
        # JSON callbacks already return the chosen preset values. On legacy Forge use saved Settings.
        if len(layout) == 26 or preset_api() == 'json':
            wanted = native_value
        else:
            wanted = getattr(shared.opts, f'{preset}_{mode}_{field}', native_value)
        wanted = (normalized_sampler if is_sampler else normalized_scheduler)(wanted)
        allowed = {v for _, v in choices}
        if wanted not in allowed:
            wanted = default if default in allowed else choices[0][1]
        updates[i] = gr.update(choices=choices, value=wanted)
    for mode in ('t2i', 'i2i'):
        scheduler = updates[layout.index('scheduler_' + mode)].get('value')
        if (preset, scheduler) == ('h3', PIKA_SCHEDULE):
            sampler, steps = 'lcm', 6
        elif (preset, scheduler) == ('h3_image', PH3_SCHEDULE):
            sampler, steps = 'er_sde', 8
        else:
            continue
        updates[layout.index('sampler_' + mode)] = gr.update(choices=choice_s, value=sampler)
        updates[layout.index('steps_' + mode)] = gr.update(value=steps)
        updates[layout.index('cfg_' + mode)] = gr.update(value=1.0)
    return updates


def manual_indices(count):
    layout = layout_for_count(count)
    return sampling_indices(count) + tuple(layout.index(k) for k in ('steps_t2i', 'steps_i2i', 'cfg_t2i', 'cfg_i2i'))


def sync_native_models(main_entry, selected, values):
    # New Forge separates preset UI updates from committing model selections.
    load = getattr(main_entry, '_load_presets', None)
    if preset_api() == 'json' and callable(load):
        if not all(isinstance(v, dict) and 'value' in v for v in values[:3]):
            raise RuntimeError('Forge model preset callback returned an unknown format')
        load(*(v['value'] for v in values[:3]), selected)
