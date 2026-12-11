# Copyright 2026 Marcus Furlong <furlongm@gmail.com>
#
# This file is part of Patchman.
#
# Patchman is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 3 only.
#
# Patchman is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Patchman. If not, see <http://www.gnu.org/licenses/>

from importlib import import_module

from django.apps import apps
from django.test import TestCase, override_settings

from arch.models import MachineArchitecture
from repos.models import Mirror, Repository
from repos.utils import add_mirrors_from_urls

migration = import_module('repos.migrations.0010_strip_mirror_url_trailing_slash')


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class StripMirrorUrlTrailingSlashTests(TestCase):
    """Tests for repos migration 0010."""

    def setUp(self):
        arch = MachineArchitecture.objects.create(name='x86_64')
        self.repo = Repository.objects.create(name='epel', arch=arch, repotype=Repository.RPM)

    def run_migration(self):
        migration.strip_mirror_url_trailing_slash(apps, None)

    def urls(self):
        return list(Mirror.objects.values_list('url', flat=True))

    def test_slash_stripped(self):
        """A mirror stored with a trailing slash is not duplicated by its metalink."""
        Mirror.objects.create(repo=self.repo, url='https://m.example.com/epel/9/x86_64/')
        self.run_migration()
        add_mirrors_from_urls(self.repo, ['https://m.example.com/epel/9/x86_64/repodata/repomd.xml'])
        self.assertEqual(self.urls(), ['https://m.example.com/epel/9/x86_64'])

    def test_slash_duplicate_removed(self):
        """A mirror with a trailing slash is removed if one without already exists."""
        kept = Mirror.objects.create(repo=self.repo, url='https://m.example.com/epel/9/x86_64')
        Mirror.objects.create(repo=self.repo, url='https://m.example.com/epel/9/x86_64/')
        self.run_migration()
        self.assertEqual(list(Mirror.objects.values_list('id', flat=True)), [kept.id])
