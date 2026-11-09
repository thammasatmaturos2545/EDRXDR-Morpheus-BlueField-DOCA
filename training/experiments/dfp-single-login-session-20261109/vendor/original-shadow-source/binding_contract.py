from pathlib import Path
import re
from adapter_core import need
IMAGE="sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e"
ADAPTER=Path("/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-cpu-adapter-RMNy70Z4")
WORK=Path("/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd")
CODE=Path("/mnt/nexus-copilot-mQTssj/dfp-cpu-development-UGfTPw89/dfp-auth-cpu-development")

def validate_binding(binding):
    need(binding.get('schema') == 'dfp-existing-cpu-model-binding-1'
         and binding.get('endpoint_id') == '003' and binding.get('dtype') == 'float64'
         and binding.get('training_allowed') is False
         and binding.get('automated_response_allowed') is False
         and binding.get('existing_container', {}).get('image') == IMAGE,
         'BINDING_SCOPE_CHANGED')
    files = binding.get('checked_files')
    need(type(files) is dict and 5 <= len(files) <= 110, 'BINDING_FILE_COUNT')
    for name, expected in files.items():
        path = Path(name)
        need(path.is_absolute() and '..' not in path.parts
             and any(path.is_relative_to(root) for root in (ADAPTER, WORK, CODE)),
             'BINDING_FILE_OUTSIDE_KNOWN_ROOTS')
        need(type(expected) is str and re.fullmatch('[0-9a-f]{64}', expected) is not None,
             'BINDING_DIGEST_SCHEMA')
    models = binding.get('models')
    need(type(models) is list and len(models) == 2, 'TWO_BOUND_MODELS_REQUIRED')
    subjects, paths = set(), set()
    for model in models:
        need(type(model) is dict and set(model) ==
             {'subject_ref', 'model_path', 'model_sha256', 'bytes', 'artifact_path_ref'}, 'MODEL_BINDING_SCHEMA')
        path = Path(model['model_path'])
        need(path.is_relative_to(WORK) and '..' not in path.parts
             and path.suffix in ('.pkl', '.pickle') and str(path) in files
             and files[str(path)] == model['model_sha256'], 'MODEL_BINDING_PATH_OR_DIGEST')
        need(re.fullmatch('[0-9a-f]{64}', str(model['subject_ref'])) is not None
             and model['subject_ref'] not in subjects and str(path) not in paths,
             'MODEL_BINDING_IDENTITY')
        subjects.add(model['subject_ref'])
        paths.add(str(path))
