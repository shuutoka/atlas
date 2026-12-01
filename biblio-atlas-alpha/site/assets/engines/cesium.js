import {
  MapEngine,
  loadScript,
  rangeAt,
  scaleAt,
  zoomAt,
  rad,
  clamp,
  density,
  sprite,
  terrain,
} from "./common.js";
export class CesiumEngine extends MapEngine {
  async initialize(s) {
    await loadScript("vendor/Cesium/Cesium.js", "Cesium");
    if (this.dead) return;
    const C = window.Cesium;
    this.C = C;
    this.v = new C.Viewer(this.host, {
      useBrowserRecommendedResolution: false,
      baseLayer: false,
      baseLayerPicker: false,
      geocoder: false,
      timeline: false,
      animation: false,
      scene3DOnly: false,
      shouldAnimate: false,
      homeButton: false,
      navigationHelpButton: false,
      sceneModePicker: false,
      fullscreenButton: false,
      infoBox: false,
      selectionIndicator: false,
      requestRenderMode: true,
      maximumRenderTimeChange: Infinity,
    });
    this.v.scene.globe.baseColor = C.Color.fromCssColorString("#31565b");
    this.v.scene.globe.depthTestAgainstTerrain = true;
    const scene = this.v.scene;
    this.pins = new Map();
    this.visiblePins = [];
    this.overlay=document.createElement("div");
    this.overlay.style.cssText="position:absolute;inset:0;pointer-events:none;overflow:hidden";
    this.v.container.append(this.overlay);
    this.imageErrors=0;
    scene.postRender.addEventListener(()=>this.projectPins());
    this.pendingTiles = 0;
    scene.globe.tileLoadProgressEvent.addEventListener((count) => {
      this.pendingTiles = count;
    });
    this.canvas = this.v.canvas;
    this.v.camera.percentageChanged = 0.05;
    this.v.scene.postRender.addEventListener(() => {
      this.frame();
      this.lastFrameTime = performance.now();
      this.events.cameraChanged?.();
    });
    this.v.screenSpaceEventHandler.setInputAction((e) => {
      const item=this.pickable?.findLast(b=>e.position.x>=b.x-b.size/2 && e.position.x<=b.x+b.size/2 &&
        e.position.y>=b.y-b.size && e.position.y<=b.y)?.item;
      if (item) this.events.pick(item);
    }, C.ScreenSpaceEventType.LEFT_CLICK);
    this.setQuality(s.quality);
    this.setImagery(s.image);
    this.setCamera(s.camera);
  }
  get tilesReady() {
    return this.v.scene.globe.tilesLoaded;
  }
  setQuality(q) {
    const compactDevice =
      navigator.hardwareConcurrency <= 4 || navigator.deviceMemory <= 4;
    const pixelRatio =
      q === "auto" && compactDevice ? Math.min(2, density(q)) : density(q);
    this.v.resolutionScale = pixelRatio / (devicePixelRatio || 1);
    this.v.scene.globe.maximumScreenSpaceError =
      q === "high" ? 1 : q === "perf" ? 4 : 2;
    this.v.scene.msaaSamples = q === "perf" ? 1 : 4;
    this.resize();
  }
  setImagery(p) {
    const C = this.C,
      l = this.v.imageryLayers;
    l.removeAll();
    this.imageErrors = 0;
    const provider = new C.UrlTemplateImageryProvider({
      url: p.url,
      maximumLevel: p.max,
      credit: new C.Credit(p.credit),
    });
    provider.errorEvent.addEventListener(() => {this.imageErrors++;this.events.tileError("imagerie")});
    l.addImageryProvider(provider);
    this.v.scene.requestRender();
  }
  async setTerrain(id) {
    const C = this.C;
    const token = (this.terrainToken = Symbol());
    let p;
    if (id === "none") p = new C.EllipsoidTerrainProvider();
    else if (id === "ion") {
      const res = await C.IonResource.fromAssetId(1, {
        accessToken: window.ATLAS_SETTINGS.cesiumIonToken,
      });
      p = await C.CesiumTerrainProvider.fromUrl(res, {
        requestVertexNormals: true,
      });
    } else
      p = await C.CesiumTerrainProvider.fromUrl(terrain[id].mesh, {
        requestVertexNormals: true,
      });
    if (this.dead || this.terrainToken !== token) return;
    p.errorEvent.addEventListener(() => this.events.tileError("relief"));
    this.v.terrainProvider = p;
    this.v.scene.requestRender();
  }
  get mode() {
    const mode = this.v.scene.mode;
    return mode === this.C.SceneMode.SCENE3D
      ? "3D"
      : mode === this.C.SceneMode.SCENE2D
        ? "2D"
        : "Transition";
  }
  async setMode(mode) {
    if (this.transition) await this.transition;
    if (this.dead || this.mode === mode) return;
    const scene = this.v.scene;
    const state = this.getCameraState();
    if (mode === "2D")
      this.savedOrientation = { pitch: state.pitch, bearing: state.bearing };
    this.transition = new Promise((resolve) => {
      this.endTransition = resolve;
    });
    const done = scene.morphComplete.addEventListener(() => {
      done();
      this.lastEye = null;
      this.setCamera(
        this.afterMorph ?? {
          ...state,
          ...(mode === "3D" ? this.savedOrientation : { pitch: 0, bearing: 0 }),
        },
      );
      this.afterMorph = null;
      this.endTransition();
      this.transition = null;
    });
    if (mode === "2D") scene.morphTo2D(0.7);
    else scene.morphTo3D(0.7);
    scene.requestRender();
    return this.transition;
  }
  setCamera(s) {
    const C = this.C,
      c = this.v.camera,
      surface = this.v.scene.globe.getHeight(C.Cartographic.fromDegrees(s.lon, s.lat)),
      t = C.Cartesian3.fromDegrees(s.lon, s.lat, surface ?? s.elevation ?? 0);
    if (this.mode === "Transition") {
      this.afterMorph = { ...s };
      return;
    }
    if (this.mode === "2D") {
      const width = (scaleAt(s.lat) * this.host.clientWidth) / 2 ** s.zoom;
      c.setView({ destination: C.Cartesian3.fromDegrees(s.lon, s.lat, width) });
      this.last = { ...s, pitch: 0, bearing: 0 };
      this.v.scene.requestRender();
      return;
    }
    c.lookAt(
      t,
      new C.HeadingPitchRange(
        s.bearing * rad,
        (clamp(s.pitch, 0, 84) - 90) * rad,
        rangeAt(s, this.host.clientHeight, c.frustum.fovy),
      ),
    );
    c.lookAtTransform(C.Matrix4.IDENTITY);
    if (s.pitch === 0) {
      // At nadir the eye and target share a vertical axis; lookAt alone loses the heading.
      c.setView({
        orientation: { heading: s.bearing * rad, pitch: -Math.PI / 2, roll: 0 },
      });
    }
    this.last = { ...s };
    this.lastEye = C.Cartesian3.clone(c.positionWC);
    this.lastDir = C.Cartesian3.clone(c.directionWC);
    this.lastUp = C.Cartesian3.clone(c.upWC);
    this.v.scene.requestRender();
  }
  getCameraState() {
    const C = this.C,
      c = this.v.camera;
    if (this.mode === "Transition") return this.last;
    if (this.mode === "2D") {
      const pos = c.pickEllipsoid(
        new C.Cartesian2(
          this.canvas.clientWidth / 2,
          this.canvas.clientHeight / 2,
        ),
      );
      if (!pos) return this.last;
      const geo = C.Cartographic.fromCartesian(pos);
      const lat = geo.latitude / rad;
      return {
        lon: geo.longitude / rad,
        lat,
        elevation:
          this.v.terrainProvider instanceof C.EllipsoidTerrainProvider
            ? 0
            : this.v.scene.globe.getHeight(geo) || 0,
        bearing: 0,
        pitch: 0,
        zoom: clamp(
          Math.log2(
            (scaleAt(lat) * this.canvas.clientWidth) /
              (c.frustum.right - c.frustum.left),
          ),
          0,
          22,
        ),
      };
    }
    if (
      this.lastEye &&
      C.Cartesian3.distance(c.positionWC, this.lastEye) < 0.05 &&
      C.Cartesian3.distance(c.directionWC, this.lastDir) < 1e-8 &&
      C.Cartesian3.distance(c.upWC, this.lastUp) < 1e-8
    )
      return this.last;
    const ray = c.getPickRay(
      new C.Cartesian2(
        this.canvas.clientWidth / 2,
        this.canvas.clientHeight / 2,
      ),
    );
    const t =
      (!(this.v.terrainProvider instanceof C.EllipsoidTerrainProvider) &&
        this.v.scene.globe.pick(ray, this.v.scene)) ||
      c.pickEllipsoid(
        new C.Cartesian2(
          this.canvas.clientWidth / 2,
          this.canvas.clientHeight / 2,
        ),
      );
    if (!t) return this.last;
    const geo = C.Cartographic.fromCartesian(t),
      lat = geo.latitude / rad,
      dist = C.Cartesian3.distance(t, c.positionWC);
    const local = C.Matrix4.multiplyByPoint(
      C.Matrix4.inverseTransformation(
        C.Transforms.eastNorthUpToFixedFrame(t),
        new C.Matrix4(),
      ),
      c.positionWC,
      new C.Cartesian3(),
    );
    return {
      lon: geo.longitude / rad,
      lat,
      elevation: geo.height,
      zoom: zoomAt(lat, dist, this.host.clientHeight, c.frustum.fovy),
      bearing:
        Math.hypot(local.x, local.y) < 0.1
          ? c.heading / rad
          : Math.atan2(-local.x, -local.y) / rad,
      pitch: clamp(Math.acos(clamp(local.z / dist, -1, 1)) / rad, 0, 84),
    };
  }
  async elevation(lon, lat) {
    const C = this.C,
      pos = C.Cartographic.fromDegrees(lon, lat),
      p = this.v.terrainProvider;
    if (p instanceof C.EllipsoidTerrainProvider) return 0;
    if (p.availability) {
      try {
        return (await C.sampleTerrainMostDetailed(p, [pos]))[0].height || 0;
      } catch {}
    }
    return this.v.scene.globe.getHeight(pos) || 0;
  }
  // Occlude the geographic anchor as a unit. The sprite and count share one hit box.
  projectPins(){
    const C=this.C,scene=this.v.scene, camera=this.v.camera;
    this.pickable=[];
    for(const pin of this.visiblePins){
      const geo=pin.geo;
      geo.height=scene.globe.getHeight(geo)??0;
      const pos=scene.globe.ellipsoid.cartographicToCartesian(geo);
      const screen=scene.cartesianToCanvasCoordinates(pos);
      let visible=screen && screen.x>=-pin.size && screen.y>=0 &&
        screen.x<this.canvas.clientWidth+pin.size && screen.y<this.canvas.clientHeight+pin.size;
      if(visible && this.mode==="3D"){
        const ray=camera.getPickRay(screen);
        const delta=C.Cartesian3.subtract(pos,camera.positionWC,new C.Cartesian3());
        const range=C.Cartesian3.dot(delta,ray.direction);
        const earth=C.IntersectionTests.rayEllipsoid(ray,scene.globe.ellipsoid);
        const tolerance=Math.max(2,range*0.000002);
        visible=range>0 && !(geo.height>=0 && earth && earth.start>0 && earth.start<range-tolerance);
        if(visible){
          const hit=scene.globe.pick(ray,scene);
          visible=!hit || C.Cartesian3.distance(hit,camera.positionWC)>=range-tolerance;
        }
      }
      pin.img.hidden=!visible;
      if(visible){
        pin.x=screen.x;pin.y=screen.y;
        pin.img.style.transform="translate("+Math.round(pin.x-pin.size/2)+"px,"+Math.round(pin.y-pin.size)+"px)";
        this.pickable.push(pin);
      }
    }
  }
  renderMarkers(items){
    const keep=new Set();
    this.visiblePins=items.map(item=>{
      keep.add(item.key);
      let pin=this.pins.get(item.key);
      if(!pin){
        const img=document.createElement("img");img.hidden=true;img.alt="";
        img.style.cssText="position:absolute;left:0;top:0;pointer-events:none";
        this.overlay.append(img);pin={img};this.pins.set(item.key,pin);
      }
      if(pin.item?.icon!==item.icon || pin.item?.count!==item.count || !pin.item)pin.img.src=sprite(item);
      pin.item=item;pin.geo=this.C.Cartographic.fromDegrees(item.lon,item.lat);
      pin.size=pin.img.width=pin.img.height=item.count?40:26;
      return pin;
    });
    for(const [key,pin] of this.pins)if(!keep.has(key)){pin.img.remove();this.pins.delete(key)}
    this.v.scene.requestRender();
  }
  resize() {
    this.v.resize();
    this.v.scene.requestRender();
  }
  destroy() {
    this.overlay?.remove();
    super.destroy();
    this.endTransition?.();
    if (this.v && !this.v.isDestroyed()) this.v.destroy();
  }
}
