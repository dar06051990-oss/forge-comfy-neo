"""Standalone compatibility adapter tests; run in their own Python process.

These tests intentionally use stub modules for Forge and Gradio.
Run: python tests/compat_preview_checks.py
"""
import sys
import types
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from pathlib import Path
import importlib.util

pkg = types.ModuleType('forge_h3'); pkg.__path__ = []
sys.modules['forge_h3'] = pkg
spec = importlib.util.spec_from_file_location('forge_h3.forge_compat', Path(__file__).resolve().parents[1] / 'forge_h3' / 'forge_compat.py')
fc = importlib.util.module_from_spec(spec); sys.modules[spec.name] = fc; spec.loader.exec_module(fc)
sm = types.ModuleType('forge_h3.comfy_sampler_ui')
sm.FALLBACK_SAMPLERS = ('euler', 'res_multistep', 'er_sde', 'lcm')
sm.FALLBACK_SCHEDULERS = ('simple', 'beta')
sm.available_choices = lambda: (list(sm.FALLBACK_SAMPLERS), list(sm.FALLBACK_SCHEDULERS))
sm.normalized_sampler = sm.normalized_scheduler = lambda x: str(x or '').lower().replace(' ', '_')
sm.PIKA_SCHEDULE = 'pika_h3_flex'; sm.PIKA_LABEL = 'Pika H3 Flex'
sm.PH3_SCHEDULE = 'p_h3_image'; sm.PH3_LABEL = 'P-H3-Image'
sm.h3_choices = lambda a, b: (list(dict.fromkeys([*a, 'lcm'])), [*b, sm.PIKA_SCHEDULE])
sys.modules[sm.__name__] = sm
sys.modules['gradio'] = NS(update=lambda **kw: {'__type__': 'update', **kw})


def fake_legacy():
    p = NS(PresetArch=NS(choices=lambda: ['sd', 'anima', 'h3', 'h3_image', 'comfy_anima']), register=lambda x: None, is_video=lambda name: 16 if name == 'wan' else 0)
    for name in fc.LEGACY_REGISTRIES:
        setattr(p, name, {})
    return p


def fake_json():
    registry = {}
    def register(name, p):
        if name in registry:
            raise ValueError('duplicate')
        assert p['name'] == p['arch'] == name
        for m in ['t2i', 'i2i', 'hr']:
            assert all(k in p[m] for k in ('sampler', 'scheduler', 'step', 'cfg', 'width', 'height'))
        registry[name] = p
    return NS(PresetArch=NS(choices=lambda: ['sd', 'anima'] + list(registry)), register_arch=register, load_presets=lambda *a: None, registry=registry)


def shared(disabled=(), **opts):
    return NS(cmd_opts=NS(disable_preset=disabled, sort_preset=False), opts=NS(**opts))


class CompatibilityTests(unittest.TestCase):
    def test_api_modes(self):
        self.assertEqual(fc.preset_api(fake_legacy()), 'legacy')
        self.assertEqual(fc.preset_api(fake_json()), 'json')
        self.assertEqual(fc.preset_api(NS()), 'unsupported')

    def test_json_registration_idempotent(self):
        p = fake_json(); fc.register_json_presets(p, shared()); fc.register_json_presets(p, shared())
        self.assertEqual(set(p.registry), set(fc.COMFY_PRESETS))
        self.assertEqual(p.registry['h3_image']['t2i']['step'], 6)
        self.assertEqual(p.registry['comfy_anima']['i2i']['scheduler'], 'beta')
        self.assertEqual(p.registry['h3']['t2i']['shift'], 12.0)

    def test_disabled_preset(self):
        p = fake_json(); fc.register_json_presets(p, shared('anima h3'))
        self.assertEqual(list(p.registry), ['h3_image'])

    def test_legacy_lists(self):
        native, comfy = fc.preset_choices(shared(), presets=fake_legacy())
        self.assertEqual(native, ['sd', 'anima'])
        self.assertEqual([x[1] for x in comfy], list(fc.COMFY_PRESETS))

    def test_json_names_not_arch(self):
        p = fake_json(); main = NS(ALL_PRESETS={'SD1': NS(arch='sd'), 'Anima': NS(arch='anima'), 'My SD': NS(arch='sd'), 'h3': NS(arch='h3'), 'h3_image': NS(arch='h3_image'), 'comfy_anima': NS(arch='comfy_anima')})
        native, comfy = fc.preset_choices(shared(['anima']), main_entry=main, presets=p)
        self.assertEqual(native, ['SD1', 'My SD'])
        self.assertEqual([x[1] for x in comfy], ['h3', 'h3_image'])

    def test_json_saved_sampler(self):
        main = NS(ALL_PRESETS={'h3': NS(t2i=NS(sampler='lcm'))})
        self.assertEqual(fc.saved_sampling('h3', 't2i', 'sampler', 'euler', opts=NS(h3_t2i_sampler='er_sde'), presets=fake_json(), main_entry=main), 'lcm')

    def test_legacy_saved_sampler(self):
        self.assertEqual(fc.saved_sampling('h3', 't2i', 'sampler', 'euler', opts=NS(h3_t2i_sampler='er_sde'), presets=fake_legacy()), 'er_sde')

    def test_frame_fps(self):
        p = fake_json(); entry = NS(ALL_PRESETS={'Wan': NS(arch='wan', fps=0)}, DEFAULTS={'wan': NS(fps=16)})
        with patch.dict(sys.modules, {'modules_forge': NS(presets=p, main_entry=entry)}):
            self.assertEqual(fc.native_video('Wan'), 16)
            self.assertEqual(fc.native_video('missing'), 0)
        with patch.dict(sys.modules, {'modules_forge': NS(presets=fake_legacy())}):
            self.assertEqual(fc.native_video('wan'), 16)

    def test_layout_contracts(self):
        self.assertEqual(fc.sampling_indices(22), (6, 7, 8, 9))
        self.assertEqual(fc.sampling_indices(26), (6, 8, 9, 11))
        self.assertEqual(fc.manual_indices(26), (6, 8, 9, 11, 3, 5, 18, 20))
        with self.assertRaises(RuntimeError): fc.layout_for_count(24)

    def test_legacy_sampler_and_pika(self):
        layout = fc.LAYOUT22; values = [{'value': 'Euler'} for _ in layout]; original = {i: ['Euler'] for i in fc.sampling_indices(22)}
        result = fc.apply_sampler_lists('h3', values, original, shared(h3_t2i_scheduler=sm.PIKA_SCHEDULE, h3_i2i_scheduler='simple'))
        self.assertEqual(result[layout.index('sampler_t2i')]['value'], 'lcm')
        self.assertEqual(result[layout.index('steps_t2i')]['value'], 6)
        self.assertEqual(result[layout.index('cfg_t2i')]['value'], 1.0)

    def test_json_sampler_and_ph3(self):
        layout = fc.LAYOUT26; values = [{'value': 'Euler'} for _ in layout]; values[layout.index('scheduler_t2i')] = {'value': sm.PH3_SCHEDULE}; values[layout.index('scheduler_i2i')] = {'value': 'simple'}
        values[layout.index('sampler_hr')] = {'value': 'Use same sampler'}
        originals = {i: ['Euler'] for i in fc.sampling_indices(26)}
        result = fc.apply_sampler_lists('h3_image', values, originals, shared(h3_image_t2i_scheduler='beta'))
        self.assertEqual(result[layout.index('sampler_t2i')]['value'], 'er_sde')
        self.assertEqual(result[layout.index('steps_t2i')]['value'], 8)
        self.assertEqual(result[layout.index('cfg_t2i')]['value'], 1.0)
        self.assertEqual(result[layout.index('sampler_hr')]['value'], 'Use same sampler')
        self.assertEqual(result[layout.index('sampler_i2i')]['value'], 'euler')

    def test_native_restored(self):
        for n in (22, 26):
            values = [{'value': 'Euler', 'visible': True} for _ in range(n)]
            originals = {i: ['Euler', 'Euler a'] for i in fc.sampling_indices(n)}
            out = fc.apply_sampler_lists('SDXL', values, originals, shared())
            for i in originals:
                self.assertEqual(out[i]['choices'], originals[i]); self.assertTrue(out[i]['visible'])
            self.assertEqual(out[0], values[0])

    def test_sync_model_selection_json_only(self):
        args = []; main = NS(_load_presets=lambda *x: args.append(x))
        v = [{'value': 'model'}, {'value': ['vae']}, {'value': 'Automatic'}]
        with patch.dict(sys.modules, {'modules_forge': NS(presets=fake_json())}):
            fc.sync_native_models(main, 'h3', v)
        self.assertEqual(args, [('model', ['vae'], 'Automatic', 'h3')])
        with patch.dict(sys.modules, {'modules_forge': NS(presets=fake_legacy())}):
            fc.sync_native_models(main, 'h3', v)
        self.assertEqual(len(args), 1)

    def test_unknown_output_refused(self):
        with self.assertRaises(RuntimeError):
            fc.apply_sampler_lists('h3', [{}] * 24, {}, shared())


if __name__ == '__main__': unittest.main(verbosity=2)
