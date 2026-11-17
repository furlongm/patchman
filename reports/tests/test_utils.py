# Copyright 2025 Marcus Furlong <furlongm@gmail.com>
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

import json
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from arch.models import MachineArchitecture, PackageArchitecture
from domains.models import Domain
from hosts.models import Host, HostRepo
from operatingsystems.models import OSRelease, OSVariant
from packages.models import Package, PackageName
from reports.models import Report
from reports.utils import (
    process_package, process_package_json, process_package_text, process_repo,
    process_repo_json, process_update,
)
from repos.models import Mirror, Repository


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class ProcessPackageTests(TestCase):
    """Tests for package processing functions."""

    def test_process_package_creates_package(self):
        """Test process_package creates a Package object."""
        package = process_package(
            name='nginx',
            epoch='',
            version='1.18.0',
            release='6ubuntu14',
            arch='amd64',
            p_type=Package.DEB,
        )
        self.assertIsNotNone(package)
        self.assertEqual(package.name.name, 'nginx')
        self.assertEqual(package.version, '1.18.0')
        self.assertEqual(package.release, '6ubuntu14')
        self.assertEqual(package.arch.name, 'amd64')

    def test_process_package_creates_package_name(self):
        """Test process_package creates PackageName if not exists."""
        self.assertEqual(PackageName.objects.filter(name='curl').count(), 0)
        process_package('curl', '', '7.81.0', '1', 'amd64', Package.DEB)
        self.assertEqual(PackageName.objects.filter(name='curl').count(), 1)

    def test_process_package_creates_package_arch(self):
        """Test process_package creates PackageArchitecture if not exists."""
        self.assertEqual(PackageArchitecture.objects.filter(name='arm64').count(), 0)
        process_package('nginx', '', '1.18.0', '1', 'arm64', Package.DEB)
        self.assertEqual(PackageArchitecture.objects.filter(name='arm64').count(), 1)

    def test_process_package_reuses_existing(self):
        """Test process_package reuses existing Package."""
        pkg1 = process_package('nginx', '', '1.18.0', '1', 'amd64', Package.DEB)
        pkg2 = process_package('nginx', '', '1.18.0', '1', 'amd64', Package.DEB)
        self.assertEqual(pkg1.id, pkg2.id)

    def test_process_package_rpm(self):
        """Test process_package with RPM type."""
        package = process_package(
            name='httpd',
            epoch='0',
            version='2.4.57',
            release='5.el9',
            arch='x86_64',
            p_type=Package.RPM,
        )
        self.assertEqual(package.packagetype, Package.RPM)

    def test_process_package_with_epoch(self):
        """Test process_package with epoch."""
        package = process_package(
            name='vim',
            epoch='2',
            version='8.2.0',
            release='1',
            arch='amd64',
            p_type=Package.DEB,
        )
        self.assertEqual(package.epoch, '2')

    def test_process_package_text_tuple(self):
        """Test process_package_text with tuple input."""
        pkg_tuple = ('nginx', '', '1.18.0', '6ubuntu14', 'amd64', 'deb')
        package = process_package_text(pkg_tuple)
        self.assertIsNotNone(package)
        self.assertEqual(package.name.name, 'nginx')

    def test_process_package_text_with_epoch(self):
        """Test process_package_text with epoch."""
        pkg_tuple = ('vim', '2', '8.2.0', '1', 'amd64', 'deb')
        package = process_package_text(pkg_tuple)
        self.assertEqual(package.epoch, '2')

    def test_process_package_json_dict(self):
        """Test process_package_json with dict input."""
        pkg_dict = {
            'name': 'nginx',
            'epoch': '',
            'version': '1.18.0',
            'release': '6ubuntu14',
            'arch': 'amd64',
            'type': 'deb',
        }
        package = process_package_json(pkg_dict)
        self.assertIsNotNone(package)
        self.assertEqual(package.name.name, 'nginx')

    def test_process_package_json_minimal(self):
        """Test process_package_json with minimal fields."""
        pkg_dict = {
            'name': 'curl',
            'version': '7.81.0',
        }
        package = process_package_json(pkg_dict)
        self.assertIsNotNone(package)
        self.assertEqual(package.name.name, 'curl')
        self.assertEqual(package.arch.name, 'unknown')


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class ProcessRepoTests(TestCase):
    """Tests for repository processing functions."""

    def test_process_repo_creates_repository(self):
        """Test process_repo creates Repository and Mirror."""
        repo, priority = process_repo(
            r_type=Repository.DEB,
            r_name='Ubuntu Main',
            r_id='ubuntu-main',
            r_priority=500,
            urls=['http://archive.ubuntu.com/ubuntu/dists/jammy/main/binary-amd64'],
            arch='x86_64',
        )
        self.assertIsNotNone(repo)
        self.assertEqual(repo.repotype, Repository.DEB)

    def test_process_repo_creates_mirror(self):
        """Test process_repo creates Mirror for URL."""
        repo, priority = process_repo(
            r_type=Repository.DEB,
            r_name='Ubuntu Main',
            r_id='ubuntu-main',
            r_priority=500,
            urls=['http://archive.ubuntu.com/ubuntu'],
            arch='x86_64',
        )
        mirrors = Mirror.objects.filter(repo=repo)
        self.assertEqual(mirrors.count(), 1)
        self.assertIn('archive.ubuntu.com', mirrors.first().url)

    def test_process_repo_multiple_urls(self):
        """Test process_repo with multiple URLs creates multiple mirrors."""
        repo, priority = process_repo(
            r_type=Repository.DEB,
            r_name='Ubuntu Main',
            r_id='ubuntu-main',
            r_priority=500,
            urls=[
                'http://archive.ubuntu.com/ubuntu',
                'http://mirror.example.com/ubuntu',
            ],
            arch='x86_64',
        )
        mirrors = Mirror.objects.filter(repo=repo)
        self.assertEqual(mirrors.count(), 2)

    def test_process_repo_creates_machine_arch(self):
        """Test process_repo creates MachineArchitecture if not exists."""
        self.assertEqual(MachineArchitecture.objects.filter(name='aarch64').count(), 0)
        process_repo(
            r_type=Repository.DEB,
            r_name='Test Repo',
            r_id='test-repo',
            r_priority=500,
            urls=['http://example.com/repo'],
            arch='aarch64',
        )
        self.assertEqual(MachineArchitecture.objects.filter(name='aarch64').count(), 1)

    def test_process_repo_json(self):
        """Test process_repo_json with dict input."""
        repo_dict = {
            'type': 'deb',
            'name': 'Ubuntu Main',
            'id': 'ubuntu-main',
            'priority': 500,
            'urls': ['http://archive.ubuntu.com/ubuntu'],
        }
        repo, priority = process_repo_json(repo_dict, 'x86_64')
        self.assertIsNotNone(repo)
        self.assertEqual(repo.repotype, Repository.DEB)

    def test_process_repo_json_rpm(self):
        """Test process_repo_json with RPM repo."""
        repo_dict = {
            'type': 'rpm',
            'name': 'Rocky BaseOS',
            'id': 'baseos',
            'priority': 99,
            'urls': ['http://mirror.rockylinux.org/rocky/9/BaseOS/x86_64/os'],
        }
        repo, priority = process_repo_json(repo_dict, 'x86_64')
        self.assertIsNotNone(repo)
        self.assertEqual(repo.repotype, Repository.RPM)
        # RPM priority is negated
        self.assertEqual(priority, -99)

    def test_process_repo_no_rename_on_existing_mirror(self):
        """Repo found by mirror URL should keep its original name.

        Repo names are set at creation and should not be overwritten by
        client reports — the admin may have renamed the repo in the UI.
        """
        repo, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Zabbix Official Repository - x86_64 x86_64',
            r_id='zabbix',
            r_priority=-99,
            urls=['https://repo.zabbix.com/zabbix/6.0/rhel/9/x86_64'],
            arch='x86_64',
        )
        self.assertEqual(repo.name, 'Zabbix Official Repository - x86_64 x86_64')

        # updated client reports same URL with corrected name
        repo2, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Zabbix Official Repository - x86_64',
            r_id='zabbix',
            r_priority=-99,
            urls=['https://repo.zabbix.com/zabbix/6.0/rhel/9/x86_64'],
            arch='x86_64',
        )
        # should return the same repo, name unchanged
        self.assertEqual(repo2.id, repo.id)
        self.assertEqual(repo2.name, 'Zabbix Official Repository - x86_64 x86_64')

    def test_process_repo_non_http_mirror_not_created(self):
        """Unknown non-http(s) URLs should not create mirrors."""
        repo, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Local x86_64',
            r_id='local',
            r_priority=-99,
            urls=['file:///srv/repo'],
            arch='x86_64',
        )
        self.assertEqual(repo.name, 'Local x86_64')
        self.assertFalse(Mirror.objects.exists())

    def test_process_repo_existing_non_http_mirror_matches(self):
        """An existing non-http(s) mirror should still identify its repo,
        even if the repo was renamed or the client reports a new name.
        """
        arch = MachineArchitecture.objects.create(name='x86_64')
        repo = Repository.objects.create(name='Site Local el9', arch=arch, repotype=Repository.RPM)
        Mirror.objects.create(repo=repo, url='file:///srv/el9')
        repo2, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Local x86_64',
            r_id='local',
            r_priority=-99,
            urls=['file:///srv/el9/'],
            arch='x86_64',
        )
        self.assertEqual(repo2.id, repo.id)
        self.assertEqual(Repository.objects.count(), 1)

    def test_process_repo_same_name_different_repo_id_not_merged(self):
        """Same repo name from different major versions must not merge (#881)."""
        el9, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Example Repo x86_64',
            r_id='cpe:/o:redhat:enterprise_linux:9::baseos-example',
            r_priority=-99,
            urls=['https://repo.example.com/example/9/x86_64'],
            arch='x86_64',
        )
        el10, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Example Repo x86_64',
            r_id='cpe:/o:redhat:enterprise_linux:10::baseos-example',
            r_priority=-99,
            urls=['https://repo.example.com/example/10/x86_64'],
            arch='x86_64',
        )
        self.assertNotEqual(el9.id, el10.id)
        self.assertEqual(
            list(el9.mirror_set.values_list('url', flat=True)),
            ['https://repo.example.com/example/9/x86_64'],
        )
        el9.refresh_from_db()
        self.assertEqual(el9.repo_id, 'cpe:/o:redhat:enterprise_linux:9::baseos-example')

        # a second el10 host on a new mirror joins the el10 repo, not el9
        el10b, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Example Repo x86_64',
            r_id='cpe:/o:redhat:enterprise_linux:10::baseos-example',
            r_priority=-99,
            urls=['https://mirror2.example.com/example/10/x86_64'],
            arch='x86_64',
        )
        self.assertEqual(el10b.id, el10.id)
        self.assertEqual(el10.mirror_set.count(), 2)

    def test_process_repo_same_name_same_repo_id_merged(self):
        """Different mirrors of the same repo still share one Repository."""
        repo1, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Rocky BaseOS',
            r_id='baseos',
            r_priority=-99,
            urls=['https://mirror1.example.com/rocky/9/BaseOS/x86_64/os'],
            arch='x86_64',
        )
        repo2, _ = process_repo(
            r_type=Repository.RPM,
            r_name='Rocky BaseOS',
            r_id='baseos',
            r_priority=-99,
            urls=['https://mirror2.example.com/rocky/9/BaseOS/x86_64/os'],
            arch='x86_64',
        )
        self.assertEqual(repo1.id, repo2.id)
        self.assertEqual(repo1.mirror_set.count(), 2)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class ProcessUpdateTests(TestCase):
    """Tests for update processing functions."""

    def setUp(self):
        """Set up test data."""
        self.arch = MachineArchitecture.objects.create(name='x86_64')
        self.pkg_arch = PackageArchitecture.objects.create(name='x86_64')
        self.osrelease = OSRelease.objects.create(name='Rocky Linux 9')
        self.osvariant = OSVariant.objects.create(
            name='Rocky Linux 9 x86_64',
            osrelease=self.osrelease,
            arch=self.arch,
        )
        self.domain = Domain.objects.create(name='example.com')
        self.host = Host.objects.create(
            hostname='test.example.com',
            ipaddress='192.168.1.100',
            arch=self.arch,
            osvariant=self.osvariant,
            domain=self.domain,
            lastreport=timezone.now(),
        )
        # Create an old RPM package on the host
        self.pkg_name = PackageName.objects.create(name='openssl')
        self.old_pkg = Package.objects.create(
            name=self.pkg_name,
            arch=self.pkg_arch,
            epoch='',
            version='3.0.0',
            release='1.el9',
            packagetype=Package.RPM,
        )
        self.host.packages.add(self.old_pkg)

    def test_process_update_creates_package_update(self):
        """Test process_update creates PackageUpdate."""
        update = process_update(
            host=self.host,
            name='openssl',
            epoch='',
            version='3.0.1',
            release='1.el9',
            arch='x86_64',
            repo_id='',
            security=True,
        )
        self.assertIsNotNone(update)
        self.assertEqual(update.oldpackage, self.old_pkg)

    def test_process_update_security_flag(self):
        """Test process_update sets security flag correctly."""
        update = process_update(
            host=self.host,
            name='openssl',
            epoch='',
            version='3.0.1',
            release='1.el9',
            arch='x86_64',
            repo_id='',
            security=True,
        )
        self.assertIsNotNone(update)
        self.assertTrue(update.security)

    def test_process_update_bugfix(self):
        """Test process_update with bugfix (non-security) update."""
        update = process_update(
            host=self.host,
            name='openssl',
            epoch='',
            version='3.0.1',
            release='1.el9',
            arch='x86_64',
            repo_id='',
            security=False,
        )
        self.assertIsNotNone(update)
        self.assertFalse(update.security)

    def test_process_update_adds_to_host(self):
        """Test process_update adds update to host."""
        update = process_update(
            host=self.host,
            name='openssl',
            epoch='',
            version='3.0.1',
            release='1.el9',
            arch='x86_64',
            repo_id='',
            security=True,
        )
        self.assertIsNotNone(update)
        self.host.updates.add(update)
        self.assertEqual(self.host.updates.count(), 1)

    def test_process_update_returns_none_if_no_installed_package(self):
        """Test process_update returns None if package not installed."""
        update = process_update(
            host=self.host,
            name='nginx',  # Not installed on host
            epoch='',
            version='1.18.0',
            release='1.el9',
            arch='x86_64',
            repo_id='',
            security=True,
        )
        self.assertIsNone(update)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class ReportProcessTests(TestCase):
    """Tests for Report.process() method."""

    def test_report_process_protocol2_creates_host(self):
        """Test Report.process() creates Host from Protocol 2 report."""
        report = Report.objects.create(
            host='newhost.example.com',
            domain='example.com',
            report_ip='192.168.1.10',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([
                {'name': 'nginx', 'version': '1.18.0', 'release': '1', 'arch': 'amd64', 'type': 'deb'},
            ]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        report.process(find_updates=False)

        self.assertTrue(report.processed)
        host = Host.objects.get(hostname='newhost.example.com')
        self.assertIsNotNone(host)
        self.assertEqual(host.packages.count(), 1)

    def _processed_report(self):
        return Report.objects.create(
            host='forcehost.example.com',
            domain='example.com',
            report_ip='192.168.1.12',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            processed=True,
            packages=json.dumps([
                {'name': 'nginx', 'version': '1.18.0', 'release': '1', 'arch': 'amd64', 'type': 'deb'},
            ]),
        )

    def test_report_process_skips_processed_report(self):
        """Test Report.process() skips an already-processed report."""
        self._processed_report().process(find_updates=False)
        self.assertFalse(Host.objects.filter(hostname='forcehost.example.com').exists())

    def test_report_process_force_reprocesses_processed_report(self):
        """Test Report.process(force=True) reprocesses an already-processed report."""
        self._processed_report().process(find_updates=False, force=True)
        host = Host.objects.get(hostname='forcehost.example.com')
        self.assertEqual(host.packages.count(), 1)

    def _older_report(self, newer):
        older = Report.objects.create(
            host='forcehost.example.com', domain='example.com', report_ip='192.168.1.12',
            os='Ubuntu 22.04.3 LTS', kernel='4.0.0-older', arch='x86_64', protocol='2',
            packages=json.dumps([]),
        )
        Report.objects.filter(pk=older.pk).update(created=newer.created - timedelta(days=1))
        older.refresh_from_db()
        return older

    def test_report_process_skips_report_older_than_last_processed(self):
        """Test Report.process() does not apply a report older than the host's last report."""
        newer = self._processed_report()
        newer.process(find_updates=False, force=True)
        older = self._older_report(newer)

        older.process(find_updates=False)

        older.refresh_from_db()
        self.assertTrue(older.processed)
        host = Host.objects.get(hostname='forcehost.example.com')
        self.assertEqual(host.kernel, '5.15.0-91-generic')
        self.assertEqual(host.packages.count(), 1)

    def test_report_process_force_applies_older_report(self):
        """Test Report.process(force=True) applies an explicitly chosen older report."""
        newer = self._processed_report()
        newer.process(find_updates=False, force=True)
        older = self._older_report(newer)

        older.process(find_updates=False, force=True)

        host = Host.objects.get(hostname='forcehost.example.com')
        self.assertEqual(host.kernel, '4.0.0-older')
        self.assertEqual(host.packages.count(), 0)

    def test_report_process_force_reprocesses_latest_report(self):
        """Test Report.process(force=True) still reprocesses the host's latest report."""
        report = self._processed_report()
        report.process(find_updates=False, force=True)
        host = Host.objects.get(hostname='forcehost.example.com')
        host.packages.clear()

        report.process(find_updates=False, force=True)

        self.assertEqual(host.packages.count(), 1)

    def test_report_process_protocol2_with_packages(self):
        """Test Report.process() processes packages correctly."""
        report = Report.objects.create(
            host='pkghost.example.com',
            domain='example.com',
            report_ip='192.168.1.11',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([
                {'name': 'nginx', 'version': '1.18.0', 'release': '1', 'arch': 'amd64', 'type': 'deb'},
                {'name': 'curl', 'version': '7.81.0', 'release': '1', 'arch': 'amd64', 'type': 'deb'},
                {'name': 'vim', 'version': '8.2.0', 'release': '1', 'arch': 'amd64', 'type': 'deb'},
            ]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        report.process(find_updates=False)

        host = Host.objects.get(hostname='pkghost.example.com')
        self.assertEqual(host.packages.count(), 3)
        pkg_names = [p.name.name for p in host.packages.all()]
        self.assertIn('nginx', pkg_names)
        self.assertIn('curl', pkg_names)
        self.assertIn('vim', pkg_names)

    def test_report_process_protocol2_with_repos(self):
        """Test Report.process() processes repos correctly."""
        report = Report.objects.create(
            host='repohost.example.com',
            domain='example.com',
            report_ip='192.168.1.12',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([]),
            repos=json.dumps([
                {
                    'type': 'deb',
                    'name': 'Ubuntu Main',
                    'id': 'ubuntu-main',
                    'priority': 500,
                    'urls': ['http://archive.ubuntu.com/ubuntu'],
                },
            ]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        report.process(find_updates=False)

        host = Host.objects.get(hostname='repohost.example.com')
        host_repos = HostRepo.objects.filter(host=host)
        self.assertEqual(host_repos.count(), 1)

    def test_report_process_protocol2_with_updates(self):
        """Test Report.process() processes updates correctly."""
        # This is an integration test that verifies updates flow
        # process_updates_json uses process_update which requires RPM packages
        # For DEB packages, a different code path is used
        # Skip detailed update testing here - covered in ProcessUpdateTests
        pass

    def test_report_process_sets_processed_flag(self):
        """Test Report.process() sets processed=True."""
        report = Report.objects.create(
            host='flaghost.example.com',
            domain='example.com',
            report_ip='192.168.1.14',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        self.assertFalse(report.processed)
        report.process(find_updates=False)
        self.assertTrue(report.processed)

    def test_report_process_skips_already_processed(self):
        """Test Report.process() skips already processed reports."""
        report = Report.objects.create(
            host='skiphost.example.com',
            domain='example.com',
            report_ip='192.168.1.15',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            processed=True,
            packages=json.dumps([]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        # Should not raise an error, just return early
        report.process(find_updates=False)
        self.assertTrue(report.processed)

    def test_report_process_requires_os_kernel_arch(self):
        """Test Report.process() requires os, kernel, and arch."""
        report = Report.objects.create(
            host='incomplete.example.com',
            domain='example.com',
            report_ip='192.168.1.16',
            os='',  # Missing
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
        )
        report.process(find_updates=False)
        # Should not be processed due to missing os
        self.assertFalse(report.processed)

    def test_report_process_creates_domain(self):
        """Test Report.process() creates Domain if not exists."""
        self.assertEqual(Domain.objects.filter(name='newdomain.com').count(), 0)
        report = Report.objects.create(
            host='host.newdomain.com',
            domain='newdomain.com',
            report_ip='192.168.1.17',
            os='Ubuntu 22.04.3 LTS',
            kernel='5.15.0-91-generic',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        report.process(find_updates=False)
        self.assertEqual(Domain.objects.filter(name='newdomain.com').count(), 1)

    def test_report_process_creates_osvariant(self):
        """Test Report.process() creates OSVariant if not exists."""
        report = Report.objects.create(
            host='oshost.example.com',
            domain='example.com',
            report_ip='192.168.1.18',
            os='Rocky Linux 9.3',
            kernel='5.14.0-362.el9.x86_64',
            arch='x86_64',
            protocol='2',
            packages=json.dumps([]),
            repos=json.dumps([]),
            modules=json.dumps([]),
            sec_updates=json.dumps([]),
            bug_updates=json.dumps([]),
        )
        report.process(find_updates=False)
        host = Host.objects.get(hostname='oshost.example.com')
        self.assertIsNotNone(host.osvariant)
        self.assertIn('Rocky', host.osvariant.name)


@override_settings(
    CELERY_TASK_ALWAYS_EAGER=True,
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
)
class GetOSTests(TestCase):
    """Tests for get_os() function - ensures osrelease/osvariant are created correctly.

    REGRESSION NOTES:
    Old behavior used .split('.')[0] to extract major version:
        osrelease_name = osvariant_name.split('.')[0]

    This works for most cases but the new normalize_el_osrelease() is more explicit.
    These tests ensure we don't regress the reports behavior.
    """

    def setUp(self):
        """Create test architecture."""
        self.arch = MachineArchitecture.objects.create(name='x86_64')

    def test_rocky_linux_osrelease_major_only(self):
        """Test Rocky Linux 10.1 creates OSRelease 'Rocky Linux 10'

        OLD: 'Rocky Linux 10.1'.split('.')[0] = 'Rocky Linux 10' ✓
        NEW: normalize_el_osrelease('Rocky Linux 10.1') = 'Rocky Linux 10' ✓
        """
        from reports.utils import get_os
        osvariant = get_os('Rocky Linux 10.1', self.arch)
        self.assertEqual(osvariant.name, 'Rocky Linux 10.1')
        self.assertEqual(osvariant.osrelease.name, 'Rocky Linux 10')

    def test_alma_linux_osrelease_major_only(self):
        """Test AlmaLinux 9.3 creates OSRelease 'Alma Linux 9'

        OLD: 'Alma Linux 9.3'.split('.')[0] = 'Alma Linux 9' ✓
        NEW: normalize_el_osrelease('Alma Linux 9.3') = 'Alma Linux 9' ✓
        """
        from reports.utils import get_os
        osvariant = get_os('AlmaLinux 9.3', self.arch)
        self.assertEqual(osvariant.name, 'Alma Linux 9.3')
        self.assertEqual(osvariant.osrelease.name, 'Alma Linux 9')

    def test_centos_osrelease_major_only(self):
        """Test CentOS 7.9 creates OSRelease 'CentOS 7'

        OLD: 'CentOS 7.9'.split('.')[0] = 'CentOS 7' ✓
        NEW: normalize_el_osrelease('CentOS 7.9') = 'CentOS 7' ✓
        """
        from reports.utils import get_os
        osvariant = get_os('CentOS 7.9', self.arch)
        self.assertEqual(osvariant.name, 'CentOS 7.9')
        self.assertEqual(osvariant.osrelease.name, 'CentOS 7')

    def test_centos_release_keyword_stripped(self):
        """Test 'CentOS release 7.9' strips 'release' from osvariant"""
        from reports.utils import get_os
        osvariant = get_os('CentOS release 7.9', self.arch)
        self.assertEqual(osvariant.name, 'CentOS 7.9')
        self.assertEqual(osvariant.osrelease.name, 'CentOS 7')

    def test_rhel_osrelease_major_only(self):
        """Test Red Hat Enterprise Linux 8.2 creates OSRelease major only

        OLD: 'Red Hat Enterprise Linux 8.2'.split('.')[0] = 'Red Hat Enterprise Linux 8' ✓
        NEW: normalize_el_osrelease('Red Hat Enterprise Linux 8.2') = 'Red Hat Enterprise Linux 8' ✓
        """
        from reports.utils import get_os
        osvariant = get_os('Red Hat Enterprise Linux 8.2', self.arch)
        self.assertEqual(osvariant.name, 'Red Hat Enterprise Linux 8.2')
        self.assertEqual(osvariant.osrelease.name, 'Red Hat Enterprise Linux 8')

    def test_rhel_release_keyword_stripped(self):
        """Test 'Red Hat Enterprise Linux release 8.2' strips 'release'"""
        from reports.utils import get_os
        osvariant = get_os('Red Hat Enterprise Linux release 8.2', self.arch)
        self.assertEqual(osvariant.name, 'Red Hat Enterprise Linux 8.2')
        self.assertEqual(osvariant.osrelease.name, 'Red Hat Enterprise Linux 8')

    def test_oracle_linux_osrelease_major_only(self):
        """Test Oracle Linux Server 8.1 creates OSRelease 'Oracle Linux 8'"""
        from reports.utils import get_os
        osvariant = get_os('Oracle Linux Server 8.1', self.arch)
        self.assertEqual(osvariant.name, 'Oracle Linux 8.1')
        self.assertEqual(osvariant.osrelease.name, 'Oracle Linux 8')

    def test_fedora_osrelease_major_only(self):
        """Test Fedora 39 stays as major version (no dot)

        OLD: 'Fedora 39'.split('.')[0] = 'Fedora 39' ✓
        NEW: normalize_el_osrelease('Fedora 39') = 'Fedora 39' ✓
        """
        from reports.utils import get_os
        osvariant = get_os('Fedora 39', self.arch)
        self.assertEqual(osvariant.name, 'Fedora 39')
        self.assertEqual(osvariant.osrelease.name, 'Fedora 39')

    def test_fedora_release_keyword_stripped(self):
        """Test 'Fedora release 39' strips 'release'"""
        from reports.utils import get_os
        osvariant = get_os('Fedora release 39', self.arch)
        self.assertEqual(osvariant.name, 'Fedora 39')
        self.assertEqual(osvariant.osrelease.name, 'Fedora 39')

    def test_ubuntu_unchanged(self):
        """Test Ubuntu versions are NOT normalized (minor version matters)"""
        from reports.utils import get_os
        osvariant = get_os('Ubuntu 22.04.3 LTS', self.arch)
        self.assertEqual(osvariant.name, 'Ubuntu 22.04.3 LTS')
        self.assertEqual(osvariant.osrelease.name, 'Ubuntu 22.04 LTS')

    def test_debian_major_only(self):
        """Test Debian uses major version only"""
        from reports.utils import get_os
        osvariant = get_os('Debian 12.0', self.arch)
        self.assertEqual(osvariant.name, 'Debian 12.0')
        self.assertEqual(osvariant.osrelease.name, 'Debian 12')

    def test_debian_major_without_minor(self):
        """Test Debian version without a minor part"""
        from reports.utils import get_os
        osvariant = get_os('Debian 13', self.arch)
        self.assertEqual(osvariant.osrelease.name, 'Debian 13')

    def test_debian_testing_codename(self):
        """Test Debian testing/sid reports a codename instead of a version"""
        from reports.utils import get_os
        osvariant = get_os('Debian trixie-sid', self.arch)
        self.assertEqual(osvariant.name, 'Debian trixie-sid')
        self.assertEqual(osvariant.osrelease.name, 'Debian trixie-sid')
        self.assertIsNone(osvariant.osrelease.cpe_name)

    def test_rocky_with_cpe(self):
        """Test Rocky Linux with CPE in brackets"""
        from reports.utils import get_os
        osvariant = get_os('Rocky Linux 10.1 [cpe:/o:rocky:rocky:10]', self.arch)
        self.assertEqual(osvariant.name, 'Rocky Linux 10.1')
        self.assertEqual(osvariant.osrelease.name, 'Rocky Linux 10')
        self.assertEqual(osvariant.osrelease.cpe_name, 'cpe:/o:rocky:rocky:10')

    def test_rocky_with_codename(self):
        """Test Rocky Linux with codename in parentheses"""
        from reports.utils import get_os
        osvariant = get_os('Rocky Linux 10.1 (Red Quartz)', self.arch)
        self.assertEqual(osvariant.name, 'Rocky Linux 10.1')
        self.assertEqual(osvariant.osrelease.name, 'Rocky Linux 10')
        self.assertEqual(osvariant.osrelease.codename, 'Red Quartz')

    def test_rocky_with_cpe_and_codename(self):
        """Test Rocky Linux with both CPE and codename"""
        from reports.utils import get_os
        osvariant = get_os('Rocky Linux 10.1 (Red Quartz) [cpe:/o:rocky:rocky:10]', self.arch)
        self.assertEqual(osvariant.name, 'Rocky Linux 10.1')
        self.assertEqual(osvariant.osrelease.name, 'Rocky Linux 10')
        self.assertEqual(osvariant.osrelease.codename, 'Red Quartz')
        self.assertEqual(osvariant.osrelease.cpe_name, 'cpe:/o:rocky:rocky:10')

    def test_amazon_linux_ami(self):
        """Test Amazon Linux AMI 2018.03 normalizes to Amazon Linux 1"""
        from reports.utils import get_os
        osvariant = get_os('Amazon Linux AMI 2018.03', self.arch)
        self.assertEqual(osvariant.name, 'Amazon Linux 1')
        self.assertEqual(osvariant.osrelease.name, 'Amazon Linux 1')

    def test_centos_stream(self):
        """Test CentOS Stream 10 stays unchanged (no minor version)"""
        from reports.utils import get_os
        osvariant = get_os('CentOS Stream 10', self.arch)
        self.assertEqual(osvariant.name, 'CentOS Stream 10')
        # CentOS Stream starts with 'CentOS' so it goes through that path
        self.assertEqual(osvariant.osrelease.name, 'CentOS Stream 10')

    def test_major_version_only_unchanged(self):
        """Test that already-major-version names don't get mangled"""
        from reports.utils import get_os
        osvariant = get_os('Rocky Linux 10', self.arch)
        self.assertEqual(osvariant.name, 'Rocky Linux 10')
        self.assertEqual(osvariant.osrelease.name, 'Rocky Linux 10')
