package com.madar.field;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Pure scope, date filter and projection of observed points. Never fills route gaps. */
final class GpsWorkspace {
    static final int POINT_LIMIT=1200;
    private static final double R=6371008.8;
    private GpsWorkspace(){}
    private static String prefix(String company,String role){
        if(!"owner".equals(role))throw new IllegalArgumentException("owner_gps_only");
        return "/companies/"+BusinessIntent.canonical(company)+"/location/sessions";
    }
    static String sessionsPath(String company,String role){return prefix(company,role);}
    static String routePath(String company,String role,String session){
        return prefix(company,role)+"/"+BusinessIntent.canonical(session)+"/route";
    }
    static String query(LocalDate date,int page){
        if(date==null||date.getYear()<1900||date.getYear()>9999||page<1||page>1000)
            throw new IllegalArgumentException("invalid_tracking_filter");
        return "from="+date+"&to="+date+"&page="+page;
    }
    static final class Point {
        final double latitude,longitude;
        final long capturedAt;
        Point(double latitude,double longitude,long capturedAt){
            if(!Double.isFinite(latitude)||!Double.isFinite(longitude)||Math.abs(latitude)>90||Math.abs(longitude)>180||capturedAt<=0)
                throw new IllegalArgumentException("invalid_point");
            this.latitude=latitude;this.longitude=longitude;this.capturedAt=capturedAt;
        }
    }
    static final class XY {
        final double east,north;
        XY(double east,double north){this.east=east;this.north=north;}
    }
    static final class Plot {
        final List<List<XY>> segments;
        final int count;
        final double minEast,maxEast,minNorth,maxNorth;
        Plot(List<List<XY>> segments,int count,double minEast,double maxEast,double minNorth,double maxNorth){
            this.segments=Collections.unmodifiableList(segments);this.count=count;
            this.minEast=minEast;this.maxEast=maxEast;this.minNorth=minNorth;this.maxNorth=maxNorth;
        }
    }
    static Plot project(List<List<Point>> source){
        if(source.isEmpty())return new Plot(Collections.emptyList(),0,0,0,0,0);
        if(source.get(0).isEmpty())throw new IllegalArgumentException("empty_segment");
        Point origin=source.get(0).get(0);
        double lonScale=Math.max(0.000001,Math.cos(Math.toRadians(origin.latitude)));
        double minE=0,maxE=0,minN=0,maxN=0;
        List<List<XY>> projected=new ArrayList<>();
        int count=0;long previousTime=0;
        for(List<Point> segment:source){
            if(segment.isEmpty())throw new IllegalArgumentException("empty_segment");
            List<XY> points=new ArrayList<>();
            for(Point p:segment){
                if(++count>POINT_LIMIT||p.capturedAt<previousTime)throw new IllegalArgumentException("invalid_route");
                previousTime=p.capturedAt;
                double delta=p.longitude-origin.longitude;
                if(delta>180)delta-=360;
                if(delta< -180)delta+=360;
                double e=R*Math.toRadians(delta)*lonScale,n=R*Math.toRadians(p.latitude-origin.latitude);
                minE=Math.min(minE,e);maxE=Math.max(maxE,e);minN=Math.min(minN,n);maxN=Math.max(maxN,n);
                points.add(new XY(e,n));
            }
            projected.add(Collections.unmodifiableList(points));
        }
        return new Plot(projected,count,minE,maxE,minN,maxN);
    }
}
