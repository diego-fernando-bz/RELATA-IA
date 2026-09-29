from __future__ import annotations

import unittest

from relataia.core.mock_data import demo_projects, mock_scenes
from relataia.core.models import Project, new_id
from relataia.core.project_store import InMemoryProjectStore


class MockDataTests(unittest.TestCase):
    def test_mock_scenes_are_ordered(self) -> None:
        project = Project(id=new_id("project"), name="Prueba", idea="Una idea")
        scenes = mock_scenes(project)
        self.assertGreaterEqual(len(scenes), 1)
        self.assertEqual([scene.order for scene in scenes], list(range(1, len(scenes) + 1)))
        self.assertTrue(all(scene.narration for scene in scenes))
        self.assertTrue(all(scene.image_prompt for scene in scenes))

    def test_store_roundtrip(self) -> None:
        store = InMemoryProjectStore()
        project = Project(id="p1", name="Proyecto", idea="Idea")
        store.save_project(project)
        self.assertIs(store.get_project("p1"), project)
        self.assertEqual(store.list_projects()[0].id, "p1")
        store.delete_project("p1")
        self.assertIsNone(store.get_project("p1"))

    def test_demo_projects_exist(self) -> None:
        projects = demo_projects()
        self.assertTrue(projects)
        self.assertTrue(all(project.id for project in projects))


if __name__ == "__main__":
    unittest.main()
