function todayISODate() {
  const d = new Date();
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

function setStatus(id, text) {
  document.getElementById(id).innerText = text || "";
}

function prettyJSON(obj) {
  return JSON.stringify(obj, null, 2);
}

async function refreshSummary(date) {
  const qp = date ? `?date=${encodeURIComponent(date)}` : "";
  setStatus("summaryStatus", "正在加载汇总...");
  const res = await fetch(`/api/summary${qp}`);
  const data = await res.json();
  if (!res.ok) {
    setStatus("summaryStatus", data.error || "加载失败");
    return;
  }
  setStatus("summaryStatus", "");
  document.getElementById("totalKcal").innerText = data.total_kcal ?? 0;

  const container = document.getElementById("entries");
  container.innerHTML = "";

  (data.entries || []).forEach((e) => {
    const div = document.createElement("div");
    div.className = "entry";

    const head = document.createElement("div");
    head.className = "entry-head";

    const title = document.createElement("div");
    title.className = "entry-title";
    title.innerText = `${e.meal_tag ? e.meal_tag + " · " : ""}${e.total_kcal} 千卡`;

    const meta = document.createElement("div");
    meta.className = "entry-meta";
    meta.innerText = `${e.ts}`;

    head.appendChild(title);
    head.appendChild(meta);

    const items = document.createElement("div");
    items.className = "entry-items";

    (e.items || []).forEach((it) => {
      const line = document.createElement("div");
      line.innerHTML = `<span class="badge">${it.name}</span> 约 ${it.estimated_grams}g · ${it.kcal} kcal （${it.kcal_low}-${it.kcal_high}）`;
      items.appendChild(line);
    });

    if (e.notes) {
      const notes = document.createElement("div");
      notes.className = "entry-meta";
      notes.style.marginTop = "8px";
      notes.innerText = `备注：${e.notes}`;
      items.appendChild(notes);
    }

    div.appendChild(head);
    div.appendChild(items);
    container.appendChild(div);
  });
}

async function uploadImage() {
  const input = document.getElementById("imageInput");
  const mealTag = document.getElementById("mealTag").value || "";
  if (!input.files || input.files.length === 0) {
    alert("请先选择一张图片");
    return;
  }
  const file = input.files[0];

  const fd = new FormData();
  fd.append("image", file);
  fd.append("meal_tag", mealTag);

  setStatus("uploadStatus", "正在上传并分析...");
  document.getElementById("uploadResult").innerText = "";

  const res = await fetch("/api/upload", { method: "POST", body: fd });
  const data = await res.json();
  if (!res.ok) {
    setStatus("uploadStatus", data.error || "上传失败");
    return;
  }
  setStatus("uploadStatus", "完成 ✅ 已记录到数据库");
  document.getElementById("uploadResult").innerText = prettyJSON(data);

  const date = document.getElementById("datePicker").value || todayISODate();
  await refreshSummary(date);
}

function setupPreview() {
  const input = document.getElementById("imageInput");
  const img = document.getElementById("preview");
  input.addEventListener("change", () => {
    if (!input.files || input.files.length === 0) {
      img.style.display = "none";
      return;
    }
    const file = input.files[0];
    const url = URL.createObjectURL(file);
    img.src = url;
    img.style.display = "block";
  });
}

document.getElementById("uploadBtn").addEventListener("click", uploadImage);
document.getElementById("refreshBtn").addEventListener("click", async () => {
  const date = document.getElementById("datePicker").value || todayISODate();
  await refreshSummary(date);
});

document.getElementById("datePicker").value = todayISODate();
setupPreview();
refreshSummary(todayISODate());
