package com.agriscan.mapper;

import com.agriscan.exception.BadRequestException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import lombok.RequiredArgsConstructor;
import org.locationtech.jts.geom.*;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

@Component
@RequiredArgsConstructor
public class GeoJsonMapper {

    public static final int SRID_WGS84 = 4326;
    private static final GeometryFactory GEOMETRY_FACTORY = new GeometryFactory(new PrecisionModel(), SRID_WGS84);

    private final ObjectMapper objectMapper;

    public Point toPoint(JsonNode geoJson) {
        if (geoJson == null || geoJson.isNull()) {
            throw new BadRequestException("Point GeoJSON is required");
        }
        String type = geoJson.path("type").asText();
        if (!"Point".equalsIgnoreCase(type)) {
            throw new BadRequestException("GeoJSON type must be 'Point'");
        }
        Coordinate coord = toCoordinate(geoJson.path("coordinates"));
        Point point = GEOMETRY_FACTORY.createPoint(coord);
        point.setSRID(SRID_WGS84);
        return point;
    }

    public Polygon toPolygon(JsonNode geoJson) {
        if (geoJson == null || geoJson.isNull()) {
            throw new BadRequestException("Boundary GeoJSON is required");
        }
        String type = geoJson.path("type").asText();
        if (!"Polygon".equalsIgnoreCase(type)) {
            throw new BadRequestException("Boundary GeoJSON type must be 'Polygon'");
        }
        return buildPolygon(geoJson.path("coordinates"));
    }

    public MultiPolygon toMultiPolygon(JsonNode geoJson) {
        if (geoJson == null || geoJson.isNull()) {
            throw new BadRequestException("MultiPolygon GeoJSON is required");
        }
        String type = geoJson.path("type").asText();
        if (!"MultiPolygon".equalsIgnoreCase(type)) {
            throw new BadRequestException("GeoJSON type must be 'MultiPolygon'");
        }
        JsonNode polygonsNode = geoJson.path("coordinates");
        if (!polygonsNode.isArray() || polygonsNode.isEmpty()) {
            throw new BadRequestException("MultiPolygon coordinates must be a non-empty array of polygons");
        }
        Polygon[] polygons = new Polygon[polygonsNode.size()];
        for (int i = 0; i < polygonsNode.size(); i++) {
            polygons[i] = buildPolygon(polygonsNode.get(i));
        }
        MultiPolygon multiPolygon = GEOMETRY_FACTORY.createMultiPolygon(polygons);
        multiPolygon.setSRID(SRID_WGS84);
        if (!multiPolygon.isValid()) {
            throw new BadRequestException("Invalid MultiPolygon geometry");
        }
        return multiPolygon;
    }

    public Geometry toGeometry(JsonNode geoJson) {
        if (geoJson == null || geoJson.isNull()) {
            throw new BadRequestException("Geometry GeoJSON is required");
        }
        String type = geoJson.path("type").asText();
        if ("Polygon".equalsIgnoreCase(type)) {
            return toPolygon(geoJson);
        }
        if ("MultiPolygon".equalsIgnoreCase(type)) {
            return toMultiPolygon(geoJson);
        }
        if ("Point".equalsIgnoreCase(type)) {
            return toPoint(geoJson);
        }
        throw new BadRequestException("Unsupported GeoJSON geometry type: " + type);
    }

    private Polygon buildPolygon(JsonNode coordinatesNode) {
        if (!coordinatesNode.isArray() || coordinatesNode.isEmpty()) {
            throw new BadRequestException("Polygon coordinates must be a non-empty array of linear rings");
        }

        LinearRing shell = toLinearRing(coordinatesNode.get(0));
        LinearRing[] holes = new LinearRing[coordinatesNode.size() - 1];
        for (int i = 1; i < coordinatesNode.size(); i++) {
            holes[i - 1] = toLinearRing(coordinatesNode.get(i));
        }

        Polygon polygon = GEOMETRY_FACTORY.createPolygon(shell, holes);
        polygon.setSRID(SRID_WGS84);
        if (!polygon.isValid()) {
            throw new BadRequestException("Invalid Polygon geometry");
        }
        return polygon;
    }

    public JsonNode toGeoJson(Geometry geometry) {
        if (geometry == null) {
            return null;
        }
        if (geometry instanceof Polygon polygon) {
            return toGeoJson(polygon);
        }
        if (geometry instanceof MultiPolygon multiPolygon) {
            ObjectNode root = objectMapper.createObjectNode();
            root.put("type", "MultiPolygon");
            ArrayNode polys = objectMapper.createArrayNode();
            for (int i = 0; i < multiPolygon.getNumGeometries(); i++) {
                Polygon poly = (Polygon) multiPolygon.getGeometryN(i);
                polys.add(polygonToRingsArray(poly));
            }
            root.set("coordinates", polys);
            return root;
        }
        if (geometry instanceof Point point) {
            ObjectNode root = objectMapper.createObjectNode();
            root.put("type", "Point");
            ArrayNode coord = objectMapper.createArrayNode();
            coord.add(point.getX());
            coord.add(point.getY());
            root.set("coordinates", coord);
            return root;
        }
        throw new BadRequestException("Unsupported geometry type for serialization: " + geometry.getGeometryType());
    }

    public JsonNode toGeoJson(Polygon polygon) {
        if (polygon == null) {
            return null;
        }
        ObjectNode root = objectMapper.createObjectNode();
        root.put("type", "Polygon");
        root.set("coordinates", polygonToRingsArray(polygon));
        return root;
    }

    private ArrayNode polygonToRingsArray(Polygon polygon) {
        ArrayNode rings = objectMapper.createArrayNode();
        rings.add(ringToArray(polygon.getExteriorRing()));
        for (int i = 0; i < polygon.getNumInteriorRing(); i++) {
            rings.add(ringToArray(polygon.getInteriorRingN(i)));
        }
        return rings;
    }

    /**
     * Approximate geodesic area in square meters using spherical excess/local projection
     * as a fallback if PostGIS calculation is unavailable.
     */
    public double approximateAreaM2(Polygon polygon) {
        if (polygon == null || polygon.isEmpty()) {
            return 0.0;
        }
        Coordinate centroid = polygon.getCentroid().getCoordinate();
        double latRad = Math.toRadians(centroid.y);
        double metersPerDegLat = 111132.92 - 559.82 * Math.cos(2 * latRad) + 1.175 * Math.cos(4 * latRad);
        double metersPerDegLon = 111412.84 * Math.cos(latRad) - 93.5 * Math.cos(3 * latRad);
        return Math.abs(polygon.getArea()) * metersPerDegLat * metersPerDegLon;
    }

    private LinearRing toLinearRing(JsonNode ringNode) {
        if (!ringNode.isArray() || ringNode.size() < 4) {
            throw new BadRequestException("Polygon ring must contain at least 4 coordinate pairs");
        }
        List<Coordinate> coords = new ArrayList<>(ringNode.size());
        for (JsonNode point : ringNode) {
            coords.add(toCoordinate(point));
        }
        Coordinate first = coords.get(0);
        Coordinate last = coords.get(coords.size() - 1);
        if (!first.equals2D(last)) {
            coords.add(new Coordinate(first.x, first.y));
        }
        return GEOMETRY_FACTORY.createLinearRing(coords.toArray(new Coordinate[0]));
    }

    private Coordinate toCoordinate(JsonNode point) {
        if (!point.isArray() || point.size() < 2 || !point.get(0).isNumber() || !point.get(1).isNumber()) {
            throw new BadRequestException("Each coordinate must be numeric [longitude, latitude]");
        }
        double lon = point.get(0).asDouble();
        double lat = point.get(1).asDouble();
        if (!Double.isFinite(lon) || !Double.isFinite(lat) || lon < -180.0 || lon > 180.0 || lat < -90.0 || lat > 90.0) {
            throw new BadRequestException("Coordinates must be valid WGS84 [longitude, latitude] within bounds");
        }
        return new Coordinate(lon, lat);
    }

    private ArrayNode ringToArray(LineString ring) {
        ArrayNode array = objectMapper.createArrayNode();
        for (Coordinate coord : ring.getCoordinates()) {
            ArrayNode pt = objectMapper.createArrayNode();
            pt.add(coord.x);
            pt.add(coord.y);
            array.add(pt);
        }
        return array;
    }
}
