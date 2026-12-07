from django import forms
from django.contrib import admin
from django.utils import timezone
from django.utils.text import Truncator

from .models import Review


class ReviewAdminForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = "__all__"
        widgets = {"comment": forms.Textarea}


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    # No date_hierarchy: outside UTC it needs MySQL's timezone tables.
    # Saving here never resets approved; only the API's edit does.
    form = ReviewAdminForm
    list_display = (
        "student",
        "rating",
        "comment_preview",
        "approved",
        "created_at",
    )
    list_editable = ("approved",)
    list_filter = ("approved", "rating", "created_at")
    list_select_related = ("student__user",)
    search_fields = (
        "student__user__username",
        "student__user__email",
        "student__user__first_name",
        "student__user__last_name",
        "comment",
    )
    autocomplete_fields = ("student",)
    readonly_fields = ("created_at", "updated_at")
    actions = ("approve_reviews", "unapprove_reviews")

    @admin.display(description="comment")
    def comment_preview(self, review):
        return Truncator(review.comment).chars(60)

    @admin.action(description="Approve selected reviews")
    def approve_reviews(self, request, queryset):
        self._set_approved(request, queryset, True)

    @admin.action(description="Un-approve selected reviews")
    def unapprove_reviews(self, request, queryset):
        self._set_approved(request, queryset, False)

    def _set_approved(self, request, queryset, approved):
        # update() skips auto_now, so updated_at is set by hand.
        count = queryset.update(approved=approved, updated_at=timezone.now())
        state = "approved" if approved else "un-approved"
        self.message_user(request, f"{count} review(s) {state}.")
