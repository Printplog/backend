from django.db.models import F
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from escort.pagination import EscortPagination, paginated
from escort.auth import EscortAPIViewMixin, IsMember
from escort.models import CompanionProfile, Member
from escort.selectors import companions as selectors
from escort.serializers.companions import (
    CompanionCardSerializer,
    CompanionDetailSerializer,
    ReviewCreateSerializer,
    ReviewSerializer,
    SectionsSerializer,
)
from escort.services import reviews as review_service



def _viewer(request):
    return request.user if isinstance(request.user, Member) else None


_BROWSE_PARAMS = [
    OpenApiParameter("city", str),
    OpenApiParameter("q", str),
    OpenApiParameter("age", str, enum=list(selectors.AGE_RANGES)),
    OpenApiParameter("price", str, enum=list(selectors.PRICE_RANGES)),
    OpenApiParameter("availability", str, enum=CompanionProfile.Availability.values),
    OpenApiParameter("verified", bool),
    OpenApiParameter("sort", str, enum=list(selectors.SORTS)),
]


class CompanionListView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(parameters=_BROWSE_PARAMS, responses=paginated(CompanionCardSerializer, "PaginatedCompanionCardList"))
    def get(self, request):
        qs = selectors.filter_and_sort(selectors.public_companions(), request.query_params)
        paginator = EscortPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(CompanionCardSerializer(page, many=True).data)


class CompanionCitiesView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: {"type": "array", "items": {"type": "string"}}})
    def get(self, request):
        return Response(selectors.cities())


class CompanionSectionsView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=SectionsSerializer)
    def get(self, request):
        data = {tag: selectors.by_tag(tag) for tag in ("best_selling", "featured", "super_sexy", "recommended")}
        return Response(SectionsSerializer(data).data)


class CompanionDetailView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=CompanionDetailSerializer)
    def get(self, request, pk: str):
        viewer = _viewer(request)
        companion = selectors.companion_for_viewer(pk, viewer)
        if companion is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        if viewer is None or viewer.pk != companion.member_id:
            CompanionProfile.objects.filter(pk=companion.pk).update(profile_views=F("profile_views") + 1)
        return Response(CompanionDetailSerializer(companion, context={"viewer": viewer}).data)


class CompanionSimilarView(EscortAPIViewMixin, APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=paginated(CompanionCardSerializer, "PaginatedCompanionCardList"))
    def get(self, request, pk: str):
        companion = get_object_or_404(selectors.public_companions(), selectors.lookup_filter(pk))
        return Response(CompanionCardSerializer(selectors.similar(companion), many=True).data)


class CompanionReviewsView(EscortAPIViewMixin, APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated(), IsMember()]

    @extend_schema(responses=paginated(ReviewSerializer, "PaginatedReviewList"))
    def get(self, request, pk: str):
        companion = get_object_or_404(selectors.public_companions(), selectors.lookup_filter(pk))
        paginator = EscortPagination()
        page = paginator.paginate_queryset(selectors.visible_reviews(companion), request, view=self)
        return paginator.get_paginated_response(ReviewSerializer(page, many=True).data)

    @extend_schema(request=ReviewCreateSerializer, responses={201: ReviewSerializer})
    def post(self, request, pk: str):
        companion = get_object_or_404(selectors.public_companions(), selectors.lookup_filter(pk))
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = review_service.create_review(author=request.user, companion=companion, **serializer.validated_data)
        return Response(ReviewSerializer(review).data, status=status.HTTP_201_CREATED)
