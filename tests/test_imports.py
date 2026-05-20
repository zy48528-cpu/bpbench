from bpbench.config import load_config


def test_load_config_reads_project_yaml():
    cfg = load_config("configs/project.yaml")
    assert cfg.project.name == "bpbench"
    assert cfg.data.main_dataset == "pulsedb"
