"""The Helm chart sets environment variables by name, and the app ignores names it doesn't know."""

from pathlib import Path

import yaml

from places.config import Settings
from places.worker.config import WorkerSettings

CHART = Path(__file__).parent.parent / "charts" / "places"
CONTROLLERS = yaml.safe_load((CHART / "values.yaml").read_text())["controllers"]


def test_chart_only_sets_known_settings() -> None:
    main = CONTROLLERS["main"]
    app = main["containers"]["main"]["env"].keys() | main["initContainers"]["migrate"]["env"].keys()
    assert app <= Settings.model_fields.keys()
    assert CONTROLLERS["worker"]["containers"]["main"]["env"].keys() <= WorkerSettings.model_fields.keys()


def test_chart_never_runs_two_writers() -> None:
    assert (CONTROLLERS["main"]["replicas"], CONTROLLERS["main"]["strategy"]) == (1, "Recreate")
    # Without a fixed name, turning on the worker renames the deployment while the old pod still runs.
    assert CONTROLLERS["main"]["forceRename"]


def test_app_and_worker_share_only_the_workers_token() -> None:
    reference = CONTROLLERS["main"]["containers"]["main"]["env"]["PLACES_WORKER_TOKEN"]["valueFrom"]["secretKeyRef"]
    (secret,) = CONTROLLERS["worker"]["containers"]["main"]["envFrom"]
    assert (reference["name"], reference["key"]) == (secret["secret"], "PLACES_WORKER_TOKEN")
    # Installations without the worker have no such secret.
    assert reference["optional"] is True


def test_worker_gets_neither_the_secrets_nor_the_volume_of_the_app() -> None:
    values = yaml.safe_load((CHART / "values.yaml").read_text())
    assert values["workerExistingSecret"] != values["existingSecret"]
    assert ".Values.existingSecret" not in str(CONTROLLERS["worker"])
    assert values["persistence"]["data"]["advancedMounts"].keys() == {"main"}
