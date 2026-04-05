Import("env")  # noqa: F821

from pathlib import Path
import shutil


PATCH_MARKER = "def _framework_component_relpath(src_path_obj):"
OLD_HEADER = (
    '    # Canonical, symlink-resolved absolute path of the components directory\n'
    '    components_dir_path = (Path(FRAMEWORK_DIR) / "components").resolve()\n'
)
NEW_HEADER = (
    '    # Canonical, symlink-resolved absolute path of the components directory.\n'
    '    # Some platform packages build against a project-local framework copy under\n'
    '    # .platformio-local/packages/framework-espidf/components, so detect those roots\n'
    '    # directly from the source path as well.\n'
    '    components_dir_path = (Path(FRAMEWORK_DIR) / "components").resolve()\n'
    '\n'
    '    def _framework_component_relpath(src_path_obj):\n'
    '        try:\n'
    '            return src_path_obj.relative_to(components_dir_path)\n'
    '        except ValueError:\n'
    '            pass\n'
    '\n'
    '        parts = src_path_obj.parts\n'
    '        for idx in range(len(parts) - 1):\n'
    '            if parts[idx] == "framework-espidf" and idx + 1 < len(parts) and parts[idx + 1] == "components":\n'
    '                return Path(*parts[idx + 2 :])\n'
    '\n'
    '        return None\n'
)
OLD_BLOCK = (
    '            try:\n'
    '                rel = src_path_obj.relative_to(components_dir_path)\n'
    '                obj_path = str(Path(obj_path) / str(rel))\n'
    '            except ValueError:\n'
    '                # Preserve project substructure when possible\n'
    '                try:\n'
    '                    rel_prj = src_path_obj.relative_to(Path(project_src_dir).resolve())\n'
    '                    obj_path = str(Path(obj_path) / str(rel_prj))\n'
    '                except ValueError:\n'
    '                    if not os.path.isabs(source["path"]):\n'
    '                        obj_path = str(Path(obj_path) / source["path"])\n'
    '                    else:\n'
    '                        obj_path = str(Path(obj_path) / os.path.basename(src_path))\n'
)
NEW_BLOCK = (
    '            rel = _framework_component_relpath(src_path_obj)\n'
    '            if rel is not None:\n'
    '                obj_path = str(Path(obj_path) / str(rel))\n'
    '            else:\n'
    '                # Preserve project substructure when possible\n'
    '                try:\n'
    '                    rel_prj = src_path_obj.relative_to(Path(project_src_dir).resolve())\n'
    '                    obj_path = str(Path(obj_path) / str(rel_prj))\n'
    '                except ValueError:\n'
    '                    if not os.path.isabs(source["path"]):\n'
    '                        obj_path = str(Path(obj_path) / source["path"])\n'
    '                    else:\n'
    '                        obj_path = str(Path(obj_path) / os.path.basename(src_path))\n'
)


def candidate_builder_paths():
    platform = env.PioPlatform()
    project_dir = Path(env.subst("$PROJECT_DIR")).resolve()
    candidates = [
        project_dir
        / ".platformio-local"
        / "platforms"
        / platform.name
        / "builder"
        / "frameworks"
        / "espidf.py",
        Path(platform.get_dir()) / "builder" / "frameworks" / "espidf.py",
    ]
    unique_candidates = []
    seen = set()
    for path in candidates:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        unique_candidates.append(path)
    return unique_candidates


def patch_espidf_builder(builder_path):
    text = builder_path.read_text()
    if PATCH_MARKER in text:
        print(f"ESP-IDF builder already patched: {builder_path}")
        return

    if OLD_HEADER not in text or OLD_BLOCK not in text:
        raise RuntimeError(
            f"Unsupported espidf.py layout in {builder_path}; cannot apply local framework path workaround."
        )

    text = text.replace(OLD_HEADER, NEW_HEADER, 1)
    text = text.replace(OLD_BLOCK, NEW_BLOCK, 1)
    builder_path.write_text(text)
    print(f"Patched {builder_path} for local framework source paths")


def patch_all_espidf_builders():
    found_builder = False
    for builder_path in candidate_builder_paths():
        if not builder_path.is_file():
            continue
        found_builder = True
        patch_espidf_builder(builder_path)

    if not found_builder:
        candidates = ", ".join(str(path) for path in candidate_builder_paths())
        print(f"Warning: ESP-IDF builder not found in expected locations: {candidates}")


def install_dependencies_lock():
    project_dir = Path(env.subst("$PROJECT_DIR")).resolve()
    source_lock = (project_dir / ".." / ".." / ".." / "dependencies.lock").resolve()
    target_lock = project_dir / "dependencies.lock"

    if not source_lock.is_file():
        print(f"Warning: dependencies lock not found at {source_lock}")
        return

    if target_lock.is_file() and target_lock.read_text() == source_lock.read_text():
        return

    shutil.copyfile(source_lock, target_lock)
    print(f"Installed {target_lock} from bundled lockfile")


def install_managed_components():
    project_dir = Path(env.subst("$PROJECT_DIR")).resolve()
    source_root = (project_dir / ".." / ".." / ".." / "managed_components").resolve()
    target_root = project_dir / "managed_components"

    if not source_root.is_dir():
        print(f"Warning: bundled managed_components directory not found at {source_root}")
        return

    for source_component in source_root.iterdir():
        if not source_component.is_dir():
            continue

        target_component = target_root / source_component.name
        source_hash = source_component / ".component_hash"
        target_hash = target_component / ".component_hash"

        if (
            target_component.is_dir()
            and source_hash.is_file()
            and target_hash.is_file()
            and source_hash.read_text() == target_hash.read_text()
        ):
            continue

        shutil.copytree(source_component, target_component, dirs_exist_ok=True)
        print(f"Installed bundled managed component {target_component}")


install_dependencies_lock()
install_managed_components()
patch_all_espidf_builders()
