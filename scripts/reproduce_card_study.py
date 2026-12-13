"""Run a stage of the sealed card study in a private directory outside the checkout."""

import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import sys

from verify_ml_artifacts import CARD, ROOT, read, verify, verify_files, verify_published

STUDY = CARD.relative_to(ROOT) / "study.py"
STAGES = {
    "register": "register",
    "audit": "audit",
    "amend": "amend",
    "fit": "fit",
    "seal": "seal_fresh",
    "evaluate": "evaluate",
}


def private_work(path):
    path = path.resolve(strict=True)
    if (not path.is_dir() or path.is_relative_to(ROOT) or ROOT.is_relative_to(path)
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise ValueError("Use a directory you own, with mode 0700, outside the checkout")
    return path


def copy_sources(source):
    verification = read(CARD / "verification.json")
    registration = read(CARD / "registration.json")
    files = dict(registration["code_and_evidence_sha256"])
    files[str(STUDY)] = verification["artifacts_sha256"]["study.py"]
    files.update(verification["protected_release_hashes"])
    for name in (
        "reports/ml/fresh_seed_confirmation_20261212/fresh_seed/registration.json",
        "reports/ml/fresh_seed_confirmation_20261212/calibration.json",
        "reports/ml/independent_confirmation_20261212/model_verification.json",
    ):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, source / name)
    for name in files:
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, source / name)
    verify_files(source, files)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    for name in ("work", "prior-work", "model"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    try:
        args.work = private_work(args.work)
        args.prior_work = args.prior_work.resolve(strict=True)
        args.model = args.model.resolve(strict=True)
        verify_published()
        registration = read(CARD / "registration.json")
        verify(args.model, registration["incumbent"]["sha256"])
        verify(args.prior_work / "sharedgraph", registration["replay_binary_sha256"])
        source = args.work / "source"
        if args.stage == "register":
            if any(args.work.iterdir()):
                raise ValueError("Register requires an empty private work directory")
            copy_sources(source)
        if private_work(source) != source:
            raise ValueError("The staged source directory must not be a symbolic link")
        path = source / STUDY
        if not path.resolve(strict=True).is_relative_to(source):
            raise ValueError("Staged study must reside inside the private run")
        verify_files(source, {str(STUDY): read(CARD / "verification.json")["artifacts_sha256"]["study.py"]})
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("archived_card_study", path)
        study = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(study)
        getattr(study, STAGES[args.stage])(args)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Card reproduction failed: {error}\n")


if __name__ == "__main__":
    main()
