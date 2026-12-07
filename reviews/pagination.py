from rest_framework.pagination import PageNumberPagination

from .constants import REVIEWS_PAGE_SIZE


class ReviewPagination(PageNumberPagination):
    # A fixed page size: the client picks the page (?page=2), not its size.
    page_size = REVIEWS_PAGE_SIZE
