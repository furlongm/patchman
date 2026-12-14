from django.test import RequestFactory, SimpleTestCase

from util.filterspecs import Filter, FilterBar


class FilterBarTests(SimpleTestCase):

    def _render(self, query_string):
        request = RequestFactory().get('/hosts/?' + query_string)
        filters = [Filter(request, 'Reboot Required', 'reboot_required', {'true': 'Yes', 'false': 'No'})]
        return str(FilterBar(request, filters))

    def test_query_values_are_escaped(self):
        output = self._render('tag=%22%3E%3Cscript%3Ealert(1)%3C/script%3E')
        self.assertNotIn('<script>', output)
        self.assertIn('tag=%22%3E%3Cscript%3Ealert%281%29%3C%2Fscript%3E', output)

    def test_malformed_query_string(self):
        output = self._render('x&a=b=c&page=2&search=foo+bar')
        self.assertIn('a=b%3Dc', output)
        self.assertIn('search=foo+bar', output)
        self.assertNotIn('page=', output)
        self.assertIn('reboot_required=true', output)

    def test_filter_keys_are_encoded(self):
        request = RequestFactory().get('/hosts/')
        filters = [Filter(request, 'Tags', 'tag', {'a&b': 'a&b'})]
        output = str(FilterBar(request, filters))
        self.assertIn('?tag=a%26b', output)

    def test_stored_filter_values_are_escaped(self):
        request = RequestFactory().get('/hosts/')
        payload = '"><img src=x onerror=alert(1)>'
        filters = [Filter(request, 'Tags', 'tag', {payload: payload})]
        output = str(FilterBar(request, filters))
        self.assertNotIn('"><img', output)
        self.assertIn('?tag=%22%3E%3Cimg+src%3Dx+onerror%3Dalert%281%29%3E', output)
