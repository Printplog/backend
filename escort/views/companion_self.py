from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from escort.auth import EscortAPIViewMixin, IsCompanionMember, UploadThrottle
from escort.models import Photo
from escort.selectors import companion_self as selectors
from escort.serializers.companion_self import (
    ApplicationSerializer,
    AvailabilitySerializer,
    OwnPhotoSerializer,
    OwnProfileSerializer,
    PhotoReorderSerializer,
    PhotoUploadSerializer,
    StatsSerializer,
    VerificationStatusSerializer,
    VerificationUploadSerializer,
)
from escort.services import companion_self as service


def _companion_or_404(request):
    companion = selectors.own_profile(request.user)
    if companion is None:
        from rest_framework.exceptions import NotFound

        raise NotFound("You don't have a companion profile yet.")
    return companion


class ApplicationView(EscortAPIViewMixin, APIView):
    @extend_schema(responses=ApplicationSerializer)
    def get(self, request):
        companion = selectors.own_profile(request.user)
        if companion is None:
            return Response({"status": "none"})
        return Response(ApplicationSerializer(companion).data)

    @extend_schema(request=ApplicationSerializer, responses=ApplicationSerializer)
    def put(self, request):
        serializer = ApplicationSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        companion = service.save_application(request.user, serializer.validated_data)
        return Response(ApplicationSerializer(companion).data)

    patch = put


class ApplicationSubmitView(EscortAPIViewMixin, APIView):
    @extend_schema(request=None, responses=ApplicationSerializer)
    def post(self, request):
        companion = service.submit_application(request.user)
        return Response(ApplicationSerializer(companion).data)


class PhotoListView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]
    parser_classes = [MultiPartParser, FormParser]

    def get_throttles(self):
        return [UploadThrottle()] if self.request.method == "POST" else super().get_throttles()

    @extend_schema(responses=OwnPhotoSerializer(many=True))
    def get(self, request):
        return Response(OwnPhotoSerializer(_companion_or_404(request).photos.all(), many=True).data)

    @extend_schema(request={"multipart/form-data": PhotoUploadSerializer}, responses={201: OwnPhotoSerializer})
    def post(self, request):
        companion = _companion_or_404(request)
        serializer = PhotoUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        photo = service.add_photo(companion, serializer.validated_data["image"])
        return Response(OwnPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)


class PhotoDetailView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]

    @extend_schema(responses={204: None})
    def delete(self, request, pk: int):
        photo = get_object_or_404(Photo, pk=pk, companion__member=request.user)
        service.delete_photo(photo)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PhotoMakeMainView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]

    @extend_schema(request=None, responses=OwnPhotoSerializer(many=True))
    def post(self, request, pk: int):
        photo = get_object_or_404(Photo, pk=pk, companion__member=request.user)
        service.make_main(photo)
        return Response(OwnPhotoSerializer(photo.companion.photos.all(), many=True).data)


class PhotoReorderView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]
    parser_classes = [JSONParser]

    @extend_schema(request=PhotoReorderSerializer, responses=OwnPhotoSerializer(many=True))
    def post(self, request):
        companion = _companion_or_404(request)
        serializer = PhotoReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service.reorder_photos(companion, serializer.validated_data["ids"])
        return Response(OwnPhotoSerializer(companion.photos.all(), many=True).data)


class VerificationView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [UploadThrottle]

    @extend_schema(
        request={"multipart/form-data": VerificationUploadSerializer},
        responses=VerificationStatusSerializer,
    )
    def post(self, request):
        companion = _companion_or_404(request)
        serializer = VerificationUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        verification = service.save_verification(companion, serializer.validated_data)
        return Response(VerificationStatusSerializer(verification).data)


class OwnProfileView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]

    @extend_schema(responses=OwnProfileSerializer)
    def get(self, request):
        return Response(OwnProfileSerializer(_companion_or_404(request)).data)

    @extend_schema(request=OwnProfileSerializer, responses=OwnProfileSerializer)
    def patch(self, request):
        companion = _companion_or_404(request)
        serializer = OwnProfileSerializer(companion, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        companion = service.update_profile(companion, serializer.validated_data)
        return Response(OwnProfileSerializer(companion).data)


class AvailabilityView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]

    @extend_schema(request=AvailabilitySerializer, responses=AvailabilitySerializer)
    def post(self, request):
        serializer = AvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        companion = service.set_available(_companion_or_404(request), serializer.validated_data["is_available_now"])
        return Response({"is_available_now": companion.is_available_now})


class StatsView(EscortAPIViewMixin, APIView):
    permission_classes = [IsCompanionMember]

    @extend_schema(responses=StatsSerializer)
    def get(self, request):
        return Response(selectors.stats(_companion_or_404(request)))
