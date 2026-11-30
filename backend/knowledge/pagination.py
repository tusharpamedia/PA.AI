from rest_framework.pagination import PageNumberPagination


class RelativePageNumberPagination(PageNumberPagination):
    """Return query strings so the browser stays on the frontend origin."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_next_link(self):
        if not self.page.has_next():
            return None
        return self._query(self.page.next_page_number())

    def get_previous_link(self):
        if not self.page.has_previous():
            return None
        return self._query(self.page.previous_page_number())

    def _query(self, page_number: int) -> str:
        params = self.request.GET.copy()
        params[self.page_query_param] = page_number
        return "?" + params.urlencode()
