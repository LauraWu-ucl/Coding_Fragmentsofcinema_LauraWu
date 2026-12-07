/* 只记录当前页面已经显示的元数据，不请求隐藏接口、不遍历站点、不下载媒体。
   这段辅助代码不构成站点对批量采集或电影再利用的许可。 */
(() => {
  const origin = "https://panoramasofcinema.ch";
  if (location.origin !== origin) throw Error("Open the Panoramas gallery first.");
  const query = new URL(location.href).searchParams.get("q") || "";
  const modalImage = document.querySelector("#img01");
  const modalTitle = document.querySelector("#info01");
  const frames = [...document.querySelectorAll("img.img_response")].map((image, index) => ({
    film_id: image.getAttribute("data-movie")?.replace(/^\//, "") || null,
    source_frame_id: image.getAttribute("data-frame")?.replace(/^\//, "") || null,
    // 只在该原图确实打开过时保存标题，避免从文件夹名称猜电影名。
    film_title: modalImage?.src === image.src ? modalTitle?.textContent?.trim() || null : null,
    source_url: location.href,
    image_url: image.src,
    scene_id: null,
    video_url: modalImage?.src === image.src ? document.querySelector("#myVid")?.src || null : null,
    scene_timestamp_seconds: null,
    display_rank: index + 1,
    collection_query: query,
    observed_at: new Date().toISOString(),
    rights_status: "unverified",
    local_media_path: null
  }));
  const snapshot = {capture_method: "active_page_dom", records: frames};
  // 输出 JSON 供研究者保存和复核；不会自动扩大采集范围或复制电影文件。
  console.log(JSON.stringify(snapshot, null, 2));
  return snapshot;
})();
