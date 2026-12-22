"""Expected native point coordinates for tests that exercise both formats."""

import pytest


@pytest.fixture
def native_coordinates():
    def for_document(scene, fmt):
        def place(x, y, *lengths):
            if fmt == "drawio":
                return [x, y, *lengths]
            factor = min(960 / scene.width, 540 / scene.height)
            return [
                480 + (x - scene.width / 2) * factor,
                270 + (y - scene.height / 2) * factor,
                *(v * factor for v in lengths),
            ]

        return place

    return for_document
