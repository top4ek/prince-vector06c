"""Repository paths shared by the build tools."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POP = ROOT / 'apple2' / '01 POP Source'
ART = ROOT / 'assets'
SRC = ROOT / 'src'
BUILD = ROOT / 'build'

LEVEL1_PATH = POP / 'Levels' / 'LEVEL1'
ROOMS_ART = ART / 'rooms'

SCENE_INC = BUILD / 'scene.inc'
SHIFT_INC = BUILD / 'shift.inc'
PHASES_FDD = BUILD / 'phases.fdd'
ROM_PATH = BUILD / 'prototype.rom'
PRINCE_FDD = ROOT / 'prince.fdd'
