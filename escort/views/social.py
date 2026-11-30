from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from escort.pagination import EscortPagination, paginated
from escort.auth import EscortAPIViewMixin, ReportThrottle
from escort.models import Member, MemberSettings
from escort.selectors import social as social_selectors
from escort.serializers.social import (
    BlockCreateSerializer,
    BlockSerializer,
    FavouriteIdsSerializer,
    FavouriteSerializer,
    FavouriteStateSerializer,
    MemberSettingsSerializer,
    ReportSerializer,
)
from escort.services import social as social_service



class SettingsView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=MemberSettingsSerializer)
    def get(self, request):
        settings, _ = MemberSettings.objects.get_or_create(member=request.user)
        return Response(MemberSettingsSerializer(settings).data)

    @extend_schema(request=MemberSettingsSerializer, responses=MemberSettingsSerializer)
    def patch(self, request):
        serializer = MemberSettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        settings = social_service.update_settings(request.user, serializer.validated_data)
        return Response(MemberSettingsSerializer(settings).data)


class FavouriteListView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=paginated(FavouriteSerializer, "PaginatedFavouriteList"))
    def get(self, request):
        paginator = EscortPagination()
        page = paginator.paginate_queryset(social_selectors.favourites_for(request.user), request, view=self)
        companions = [fav.companion for fav in page]
        saved_at = {fav.companion_id: fav.created_at for fav in page}
        data = FavouriteSerializer(companions, many=True, context={"saved_at": saved_at}).data
        return paginator.get_paginated_response(data)

    @extend_schema(request=None, responses={204: None}, operation_id="me_favourites_clear")
    def delete(self, request):
        social_service.clear_favourites(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FavouriteIdsView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=FavouriteIdsSerializer)
    def get(self, request):
        return Response({"ids": social_selectors.favourite_ids_for(request.user)})


class FavouriteDetailView(EscortAPIViewMixin, APIView):
    @extend_schema(request=None, responses=FavouriteStateSerializer, operation_id="me_favourites_add")
    def put(self, request, companion_id: int):
        social_service.add_favourite(request.user, companion_id)
        return Response({"companion_id": companion_id, "saved": True})

    @extend_schema(request=None, responses=FavouriteStateSerializer, operation_id="me_favourites_remove")
    def delete(self, request, companion_id: int):
        social_service.remove_favourite(request.user, companion_id)
        return Response({"companion_id": companion_id, "saved": False})


class BlockListView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=BlockSerializer(many=True))
    def get(self, request):
        return Response(BlockSerializer(social_selectors.blocks_for(request.user), many=True).data)

    @extend_schema(request=BlockCreateSerializer, responses={201: BlockSerializer})
    def post(self, request):
        serializer = BlockCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("member_id"):
            target = get_object_or_404(Member, pk=data["member_id"])
        else:
            target = get_object_or_404(Member, companion__pk=data["companion_id"])
        block = social_service.block(request.user, target)
        return Response(BlockSerializer(block).data, status=status.HTTP_201_CREATED)


class BlockDetailView(EscortAPIViewMixin, APIView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request, member_id: int):
        social_service.unblock(request.user, member_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReportCreateView(EscortAPIViewMixin, APIView):
    throttle_classes = [ReportThrottle]

    @extend_schema(request=ReportSerializer, responses={201: ReportSerializer})
    def post(self, request):
        serializer = ReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = social_service.create_report(request.user, **serializer.validated_data)
        return Response(ReportSerializer(report).data, status=status.HTTP_201_CREATED)
