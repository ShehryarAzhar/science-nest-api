from django.shortcuts import get_object_or_404
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from classes.permissions import IsStudent

from .models import Review
from .pagination import ReviewPagination
from .serializers import MyReviewSerializer, PublicReviewSerializer


class ReviewViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, GenericViewSet
):
    # No retrieve/update/destroy mixins, so the router makes no
    # /reviews/{id}/: a student's own review is at /reviews/me/.
    # Closed by default; only the public list is opened in get_permissions().
    permission_classes = [IsAuthenticated, IsStudent]
    # Pages only the public list; /reviews/me/ is one review.
    pagination_class = ReviewPagination

    def get_permissions(self):
        if self.action == "list":
            return [AllowAny()]
        return super().get_permissions()

    def get_queryset(self):
        if self.action == "list":
            return Review.objects.filter(approved=True).select_related(
                "student__user"
            )
        return Review.objects.filter(student=self.request.user.student)

    def get_serializer_class(self):
        if self.action == "list":
            return PublicReviewSerializer
        return MyReviewSerializer

    def get_object(self):
        # The student's one review; there is no id in the URL.
        review = get_object_or_404(self.get_queryset())
        self.check_object_permissions(self.request, review)
        return review

    def perform_create(self, serializer):
        serializer.save(student=self.request.user.student)

    @action(detail=False, methods=["get", "put", "patch", "delete"])
    def me(self, request):
        review = self.get_object()
        if request.method == "DELETE":
            review.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        if request.method == "GET":
            return Response(self.get_serializer(review).data)
        serializer = self.get_serializer(
            review,
            data=request.data,
            partial=request.method == "PATCH",
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
