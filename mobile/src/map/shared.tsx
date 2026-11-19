// Shared Google Maps (JS API) bridge used by both the web iframe and the native WebView.
import { useEffect, useRef } from "react";
import { View } from "react-native";

import { useTheme } from "@/src/theme";
import { Icon, space, T } from "@/src/ui";

export const MAPS_KEY = process.env.EXPO_PUBLIC_GOOGLE_MAPS_API_KEY;
export const MAP_UNAVAILABLE = "Map unavailable: Google Maps key not configured";

export type MapMarker = { id: string; lat: number; lng: number; label: string; color: string };
export type MapFence = { id: string; lat: number; lng: number; radius: number; name: string; color: string };
export type MapProps = {
  markers?: MapMarker[];
  geofences?: MapFence[];
  route?: { points: [number, number][]; stops: [number, number][]; color: string } | null;
  playhead?: { lat: number; lng: number } | null;
  focus?: { lat: number; lng: number; zoom?: number; key: string } | null;
  pick?: { lat: number; lng: number; radius: number } | null;
  fitKey?: string;
  onMarkerPress?: (id: string) => void;
  onMapPress?: (lat: number, lng: number) => void;
  testID?: string;
};

export function MapUnavailable({ testID }: { testID?: string }) {
  const { colors } = useTheme();
  return (
    <View testID={testID ?? "map-unavailable"} style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: space.sm, padding: space.lg, backgroundColor: colors.surfaceTertiary }}>
      <Icon name="map" size={22} color="muted" />
      <T variant="bodyStrong" color="onSurfaceTertiary" style={{ textAlign: "center" }} testID="map-unavailable-message">
        {MAP_UNAVAILABLE}
      </T>
    </View>
  );
}

/** Sends the current props to the map page whenever they change (and again after it reports ready). */
export function useMapBridge(props: MapProps, post: (m: object) => void, ready: boolean) {
  const { colors } = useTheme();
  const sentFit = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (ready) post({ type: "geofences", items: props.geofences ?? [], stroke: colors.brandPrimary });
  }, [ready, props.geofences, post, colors.brandPrimary]);
  useEffect(() => {
    if (!ready) return;
    const fit = props.fitKey !== sentFit.current;
    sentFit.current = props.fitKey;
    post({ type: "markers", items: props.markers ?? [], fit });
  }, [ready, props.markers, props.fitKey, post]);
  useEffect(() => {
    if (ready) post({ type: "route", route: props.route ?? null });
  }, [ready, props.route, post]);
  useEffect(() => {
    if (ready) post({ type: "playhead", p: props.playhead ?? null });
  }, [ready, props.playhead, post]);
  useEffect(() => {
    if (ready && props.focus) post({ type: "focus", ...props.focus });
  }, [ready, props.focus, post]);
  useEffect(() => {
    if (ready) post({ type: "pick", p: props.pick ?? null, color: colors.brandPrimary });
  }, [ready, props.pick, post, colors.brandPrimary]);
}

export function handleMapMessage(raw: string, props: MapProps, setReady: (v: boolean) => void, setFailed: (v: boolean) => void) {
  let m: any;
  try {
    m = JSON.parse(raw);
  } catch {
    return;
  }
  if (m.type === "ready") setReady(true);
  else if (m.type === "error") setFailed(true);
  else if (m.type === "marker") props.onMarkerPress?.(m.id);
  else if (m.type === "click") props.onMapPress?.(m.lat, m.lng);
}

const DARK = `[{"elementType":"geometry","stylers":[{"color":"#1d2420"}]},{"elementType":"labels.text.fill","stylers":[{"color":"#b8c0ba"}]},{"elementType":"labels.text.stroke","stylers":[{"color":"#121412"}]},{"featureType":"road","elementType":"geometry","stylers":[{"color":"#2f3833"}]},{"featureType":"road.highway","elementType":"geometry","stylers":[{"color":"#46524b"}]},{"featureType":"water","elementType":"geometry","stylers":[{"color":"#0e1a1f"}]},{"featureType":"poi","stylers":[{"visibility":"off"}]},{"featureType":"transit","stylers":[{"visibility":"off"}]}]`;

export function buildMapHtml(key: string, dark: boolean): string {
  return `<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<style>html,body,#map{margin:0;height:100%;width:100%;background:${dark ? "#121412" : "#eef0ec"}}
.mk{position:absolute;transform:translate(-50%,-100%);display:flex;flex-direction:column;align-items:center;cursor:pointer;z-index:2}
.pill{font:600 11px -apple-system,Segoe UI,Roboto,sans-serif;padding:2px 7px;border-radius:10px;background:#ffffff;color:#1a1d1a;border:1px solid rgba(0,0,0,.18);white-space:nowrap;max-width:130px;overflow:hidden;text-overflow:ellipsis;box-shadow:0 1px 3px rgba(0,0,0,.25)}
.dot{width:14px;height:14px;border-radius:50%;border:3px solid #ffffff;box-shadow:0 1px 4px rgba(0,0,0,.45);margin-top:3px}
.stop{width:12px;height:12px;border-radius:3px;border:2px solid #fff;background:#996914;transform:translate(-50%,-50%);position:absolute}
.ph{width:18px;height:18px;border-radius:50%;background:#1a73e8;border:3px solid #fff;box-shadow:0 0 0 6px rgba(26,115,232,.25);transform:translate(-50%,-50%);position:absolute;z-index:3}
</style></head><body><div id="map"></div><script>
function send(m){var s=JSON.stringify(m);if(window.ReactNativeWebView){window.ReactNativeWebView.postMessage(s)}else{parent.postMessage({__fp:1,data:s},"*")}}
window.gm_authFailure=function(){send({type:"error"})};
var map,ready=false,queue=[],markers={},fences=[],route=null,stops=[],ph=null,pick=null,pickC=null,Html;
function onMsg(e){var m=e.data;if(typeof m==="string"){try{m=JSON.parse(m)}catch(_){return}}if(!m||!m.type||m.__fp)return;ready?handle(m):queue.push(m)}
window.addEventListener("message",onMsg);document.addEventListener("message",onMsg);
function ll(a,b){return new google.maps.LatLng(a,b)}
function handle(m){
 if(m.type==="markers"){var seen={};m.items.forEach(function(it){seen[it.id]=1;var x=markers[it.id];if(!x){x=new Html(it.id,"mk");markers[it.id]=x}x.setContent('<div class="pill">'+it.label.replace(/</g,"&lt;")+'</div><div class="dot" style="background:'+it.color+'"></div>');x.pos=ll(it.lat,it.lng);x.draw()});
  Object.keys(markers).forEach(function(k){if(!seen[k]){markers[k].setMap(null);delete markers[k]}});
  if(m.fit&&m.items.length){var b=new google.maps.LatLngBounds();m.items.forEach(function(it){b.extend(ll(it.lat,it.lng))});if(m.items.length===1){map.setCenter(b.getCenter());map.setZoom(15)}else map.fitBounds(b,48)}}
 else if(m.type==="geofences"){fences.forEach(function(c){c.setMap(null)});fences=m.items.map(function(g){return new google.maps.Circle({map:map,center:ll(g.lat,g.lng),radius:g.radius,strokeColor:g.color,strokeWeight:2,fillColor:g.color,fillOpacity:.12,clickable:false})})}
 else if(m.type==="route"){if(route)route.setMap(null);stops.forEach(function(s){s.setMap(null)});stops=[];route=null;var r=m.route;if(!r||!r.points.length)return;
  route=new google.maps.Polyline({map:map,path:r.points.map(function(p){return ll(p[0],p[1])}),strokeColor:r.color,strokeWeight:4,strokeOpacity:.9});
  r.stops.forEach(function(s){var x=new Html("stop","stop");x.pos=ll(s[0],s[1]);stops.push(x);x.draw()});
  var b=new google.maps.LatLngBounds();r.points.forEach(function(p){b.extend(ll(p[0],p[1]))});map.fitBounds(b,40)}
 else if(m.type==="playhead"){if(!m.p){if(ph){ph.setMap(null);ph=null}return}if(!ph)ph=new Html("ph","ph");ph.pos=ll(m.p.lat,m.p.lng);ph.draw()}
 else if(m.type==="focus"){map.panTo(ll(m.lat,m.lng));map.setZoom(m.zoom||15)}
 else if(m.type==="pick"){if(pick){pick.setMap(null);pick=null}if(pickC){pickC.setMap(null);pickC=null}if(!m.p)return;pick=new Html("pick","ph");pick.pos=ll(m.p.lat,m.p.lng);pick.draw();
  pickC=new google.maps.Circle({map:map,center:ll(m.p.lat,m.p.lng),radius:m.p.radius,strokeColor:m.color,fillColor:m.color,fillOpacity:.15,strokeWeight:2,clickable:false});map.panTo(ll(m.p.lat,m.p.lng))}
}
function init(){
 Html=function(id,cls){this.id=id;this.div=document.createElement("div");this.div.className=cls;var self=this;
  this.div.addEventListener("click",function(ev){ev.stopPropagation();if(cls==="mk")send({type:"marker",id:self.id})});this.setMap(map)};
 Html.prototype=new google.maps.OverlayView();
 Html.prototype.onAdd=function(){this.getPanes().overlayMouseTarget.appendChild(this.div)};
 Html.prototype.onRemove=function(){if(this.div.parentNode)this.div.parentNode.removeChild(this.div)};
 Html.prototype.setContent=function(h){this.div.innerHTML=h};
 Html.prototype.draw=function(){var pr=this.getProjection();if(!pr||!this.pos)return;var p=pr.fromLatLngToDivPixel(this.pos);this.div.style.left=p.x+"px";this.div.style.top=p.y+"px"};
 map=new google.maps.Map(document.getElementById("map"),{center:{lat:20.59,lng:78.96},zoom:5,disableDefaultUI:true,zoomControl:true,gestureHandling:"greedy",clickableIcons:false,styles:${dark ? DARK : "[]"}});
 map.addListener("click",function(e){send({type:"click",lat:e.latLng.lat(),lng:e.latLng.lng()})});
 ready=true;queue.forEach(handle);queue=[];send({type:"ready"})}
</script><script async src="https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&callback=init" onerror="send({type:'error'})"></script></body></html>`;
}
