from django.test import SimpleTestCase
from api.svg_validator import validate_svg_id


class GrayscaleOnDependsFieldTests(SimpleTestCase):
    """validate_svg_id must accept .grayscale after .depends_"""

    def test_depends_grayscale(self):
        valid, err = validate_svg_id("Copy.depends_Photo.grayscale")
        self.assertTrue(valid, err)

    def test_depends_grayscale_intensity(self):
        valid, err = validate_svg_id("Copy.depends_Photo.grayscale_50")
        self.assertTrue(valid, err)

    def test_depends_grayscale_then_track(self):
        valid, err = validate_svg_id("Copy.depends_Photo.grayscale.track_name")
        self.assertTrue(valid, err)

    def test_depends_grayscale_intensity_then_track(self):
        valid, err = validate_svg_id("Copy.depends_Photo.grayscale_50.track_name")
        self.assertTrue(valid, err)

    def test_depends_without_grayscale_still_valid(self):
        valid, err = validate_svg_id("Copy.depends_Photo")
        self.assertTrue(valid, err)

    def test_grayscale_before_depends_is_invalid(self):
        """grayscale must come AFTER depends_, not before"""
        valid, _ = validate_svg_id("Copy.grayscale.depends_Photo")
        self.assertFalse(valid)

    def test_invert_on_image_and_depends_fields(self):
        for eid in (
            "Ghost.upload.invert",
            "Ghost.file.invert_80",
            "Ghost.fixed.invert",
            "Ghost.depends_Photo.invert",
            "Ghost.depends_Photo.invert_75.track_photo",
            "Ghost.upload.grayscale.invert",
            "Ghost.upload.invert.grayscale",
            "Ghost.upload.invert.editable",
            "Ghost.upload.invert.showIf_Type[ID]",
        ):
            valid, err = validate_svg_id(eid)
            self.assertTrue(valid, f"{eid}: {err}")

    def test_invert_before_depends_is_invalid(self):
        valid, _ = validate_svg_id("Ghost.invert.depends_Photo")
        self.assertFalse(valid)

    def test_invalid_invert_and_grayscale_errors(self):
        for bad_id in (
            "Ghost.invert",
            "Ghost.grayscale",
            "Ghost.upload.invert_",
            "Ghost.upload.invert_150",
            "Ghost.upload.invert_abc",
            "Ghost.upload.invert_-10",
            "Ghost.upload.grayscale_200",
            "Ghost.upload.invert.invert",
            "Ghost.upload.invert.invert_50",
            "Ghost.upload.invert_50.invert",
            "Ghost.upload.grayscale_50.grayscale",
            "Name.text.invert",
            "Name.text.editable.invert",
            "Name.text.editable.grayscale",
        ):
            valid, err = validate_svg_id(bad_id)
            self.assertFalse(valid, f"Expected invalid: {bad_id}")
            self.assertTrue(bool(err), f"Expected error message for: {bad_id}")


class InvertParserAndUpdaterTests(SimpleTestCase):
    def test_parser_extracts_invert_fields(self):
        from api.svg_parser import parse_field_from_id

        f1 = parse_field_from_id("Ghost.depends_Photo.invert")
        self.assertTrue(f1.get("requiresInvert"))
        self.assertEqual(str(f1.get("invertIntensity")), "100")

        f2 = parse_field_from_id("Ghost.upload.invert_65")
        self.assertTrue(f2.get("requiresInvert"))
        self.assertEqual(str(f2.get("invertIntensity")), "65")

    def test_updater_injects_svg_invert_filter_on_depends_and_fixed(self):
        from api.svg_updater import update_svg_from_field_updates

        svg = '<svg xmlns="http://www.w3.org/2000/svg"><image id="Photo.upload" href=""/><image id="Ghost.depends_Photo.invert" href=""/><image id="Art.fixed.invert_80" href="art.png"/></svg>'
        fields = [
            {"id": "Photo", "type": "upload", "svgElementId": "Photo.upload", "currentValue": ""},
            {"id": "Ghost", "type": "Ghost", "svgElementId": "Ghost.depends_Photo.invert", "dependsOn": "Photo", "requiresInvert": True, "invertIntensity": 100, "currentValue": ""},
            {"id": "Art", "type": "fixed", "svgElementId": "Art.fixed.invert_80", "requiresInvert": True, "invertIntensity": 80, "currentValue": ""},
        ]
        updated_svg, _ = update_svg_from_field_updates(
            svg,
            fields,
            [{"id": "Photo", "value": "data:image/png;base64,iVBORw0KGgo="}],
        )
        self.assertIn("feComponentTransfer", updated_svg)
        self.assertIn('tableValues="1 0"', updated_svg)
        self.assertIn('tableValues="0.8 0.2"', updated_svg)
        self.assertIn('filter="url(#_imgf_Ghost)"', updated_svg)
        self.assertIn('filter="url(#_imgf_Art)"', updated_svg)
