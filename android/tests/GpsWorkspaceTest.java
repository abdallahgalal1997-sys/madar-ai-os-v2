package com.madar.field;
import java.time.LocalDate;
import java.util.List;

public final class GpsWorkspaceTest {
    static void check(boolean condition){if(!condition)throw new AssertionError();}
    static void reject(Runnable work){try{work.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted invalid GPS input");}
    public static void main(String[] args){
        String company="11111111-2222-3333-4444-555555555555",session="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";
        check(GpsWorkspace.sessionsPath(company,"owner").equals("/companies/"+company+"/location/sessions"));
        check(GpsWorkspace.routePath(company,"owner",session).endsWith("/"+session+"/route"));
        reject(()->GpsWorkspace.sessionsPath(company,"rep"));
        reject(()->GpsWorkspace.routePath(company,"accountant",session));
        reject(()->GpsWorkspace.routePath(company,"owner","../analysis"));
        reject(()->GpsWorkspace.sessionsPath("foo/../bar","owner"));
        check(GpsWorkspace.query(LocalDate.of(2026,12,29),2).equals("from=2026-12-29&to=2026-12-29&page=2"));
        reject(()->GpsWorkspace.query(LocalDate.of(2026,12,29),0));
        reject(()->GpsWorkspace.query(LocalDate.of(2026,12,29),1001));
        GpsWorkspace.Point a=new GpsWorkspace.Point(30,31,1000),b=new GpsWorkspace.Point(30.001,31,2000),c=new GpsWorkspace.Point(30.003,31.001,4000);
        GpsWorkspace.Plot plot=GpsWorkspace.project(List.of(List.of(a,b),List.of(c)));
        check(plot.segments.size()==2&&plot.segments.get(0).size()==2&&plot.segments.get(1).size()==1);
        check(plot.segments.get(0).get(1).north>plot.segments.get(0).get(0).north);
        check(plot.maxNorth-plot.minNorth>300);
        check(GpsWorkspace.project(List.of(List.of(a))).count==1);
        check(GpsWorkspace.project(List.of()).count==0);
        GpsWorkspace.Plot dateline=GpsWorkspace.project(List.of(List.of(new GpsWorkspace.Point(0,179.999,1000),new GpsWorkspace.Point(0,-179.999,2000))));
        check(dateline.maxEast-dateline.minEast<300);
        reject(()->new GpsWorkspace.Point(Double.NaN,31,1000));
        reject(()->new GpsWorkspace.Point(91,31,1000));
        reject(()->new GpsWorkspace.Point(30,-181,1000));
        reject(()->GpsWorkspace.project(List.of(List.of(b,a))));
        reject(()->GpsWorkspace.project(List.of(List.of())));
        reject(()->GpsWorkspace.project(List.of(java.util.Collections.nCopies(1201,a))));
        System.out.println("Owner GPS route scope, typed filters, point limits, interruption boundaries and projection passed");
    }
}
