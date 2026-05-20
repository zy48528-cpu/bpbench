from pathlib import Path

import yaml
from pydantic import BaseModel


class ProjectConfig(BaseModel):
    name: str


class DataConfig(BaseModel):
    raw_root: str
    processed_root: str
    main_dataset: str


class SplitConfig(BaseModel):
    train_fraction: float
    val_fraction: float
    seed: int


class AppConfig(BaseModel):
    project: ProjectConfig
    data: DataConfig
    split: SplitConfig


def load_config(path: str) -> AppConfig:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    return AppConfig.model_validate(payload)
