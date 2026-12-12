
      - name: Update IPTV playlist
        env:
          SOURCE_URL: ${{ secrets.IPTV_SOURCE_URL }}
        run: |
          python - << 'EOF'
          import datetime, json, os, re
          import requests

          playlist_path = "playlist.m3u"
          deleted_log_path = "deleted_channels.json"
          prev_seen_path = "/tmp/seen_channels.json"
          source_url = os.environ.get("SOURCE_URL", "").strip()

          def norm_name(s):
              return re.sub(r"\s+", " ", (s or "").lower()).strip()

          def parse_entries(text):
              headers = []
              entries = []
              cur_extinf = None
              cur_extras = []
              for raw_line in (text or "").replace("\r", "").split("\n"):
                  s = raw_line.strip()
                  if not s:
                      continue
                  if s.startswith("#EXTM3U"):
                      if s not in headers:
                          headers.append(s)
                      continue
                  if s.startswith("#EXTVLCOPT") or s.startswith("#KODIPROP"):
                      if cur_extinf is not None:
                          cur_extras.append(s)
                      continue
                  if s.startswith("#EXTINF:"):
                      cur_extinf = s
                      cur_extras = []
                      continue
                  if s.startswith("#"):
                      continue
                  if cur_extinf is not None:
                      comma_idx = cur_extinf.find(",")
                      name = cur_extinf[comma_idx + 1:].strip() if comma_idx != -1 else "Kanal"
                      entries.append({
                          "name": name,
                          "extinf": cur_extinf,
                          "extras": list(cur_extras),
                          "url": s
                      })
                      cur_extinf = None
                      cur_extras = []
              if not headers:
                  headers = ["#EXTM3U"]
              return headers, entries

          old_text = ""
          if os.path.exists(playlist_path):
              with open(playlist_path, "r", encoding="utf-8", errors="ignore") as f:
                  old_text = f.read()

          old_headers, old_entries = parse_entries(old_text)

          new_text = ""
          if source_url:
              try:
                  resp = requests.get(source_url, timeout=20)
                  resp.raise_for_status()
                  new_text = resp.text
              except Exception as e:
                  print(f"Xəbərdarlıq: mənbə yüklənmədi ({e}). Mövcud pleylist tam saxlanılır.")

          new_headers, new_entries = parse_entries(new_text) if new_text.strip() else ([], [])

          deleted_names = set()
          deleted_urls = set()
          if os.path.exists(deleted_log_path):
              try:
                  with open(deleted_log_path, "r", encoding="utf-8") as f:
                      d = json.load(f)
                      if isinstance(d, dict):
                          deleted_names = {norm_name(x) for x in d.get("names", []) if x}
                          deleted_urls = {str(x).strip() for x in d.get("urls", []) if x}
              except Exception:
                  pass

          # Yeni mənbədəki kanalları ad və URL üzrə indekslə
          new_by_name = {}
          new_by_url = {}
          for e in new_entries:
              nn = norm_name(e["name"])
              uu = e["url"].strip()
              if nn and nn not in new_by_name:
                  new_by_name[nn] = e
              if uu and uu not in new_by_url:
                  new_by_url[uu] = e

          final_entries = []
          seen_names = set()
          seen_urls = set()

          # 1) MÖVCUD KANALLARIN HEÇ BİRİ SİLİNMİR - hamısı öz yerində saxlanılır
          for old_e in old_entries:
              nn = norm_name(old_e["name"])
              uu = old_e["url"].strip()
              matched_new = new_by_name.get(nn) or new_by_url.get(uu)

              kept = {
                  "name": old_e["name"],
                  "extinf": old_e["extinf"],
                  "extras": old_e["extras"] or (matched_new["extras"] if matched_new else []),
                  "url": matched_new["url"].strip() if (matched_new and matched_new["url"].strip()) else uu
              }
              final_entries.append(kept)
              if nn:
                  seen_names.add(nn)
              if kept["url"]:
                  seen_urls.add(kept["url"])

          # 2) Yalnız yeni əlavə olunan kanallar sona əlavə edilir (heç bir köhnə kanal silinmir)
          for e in new_entries:
              nn = norm_name(e["name"])
              uu = e["url"].strip()
              if not uu:
                  continue
              if (nn and nn in deleted_names) or (uu in deleted_urls):
                  continue
              if (nn and nn in seen_names) or (uu in seen_urls):
                  continue
              final_entries.append(e)
              if nn:
                  seen_names.add(nn)
              seen_urls.add(uu)

          headers_to_use = old_headers if old_headers else new_headers
          now_str = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=4))).strftime("%Y-%m-%d %H:%M:%S GMT+4")

          out_lines = []
          has_extm3u = False
          for h in headers_to_use:
              if h.startswith("#EXTM3U"):
                  out_lines.append(h)
                  has_extm3u = True
              elif not h.startswith("# Last-Updated:"):
                  out_lines.append(h)
          if not has_extm3u:
              out_lines.insert(0, "#EXTM3U")
          out_lines.append(f"# Last-Updated: {now_str}")

          for e in final_entries:
              out_lines.append(e["extinf"])
              for ex in e["extras"]:
                  out_lines.append(ex)
              out_lines.append(e["url"])

          with open(playlist_path, "w", encoding="utf-8") as f:
              f.write("\n".join(out_lines) + "\n")

          seen_data = {
              "names": sorted(seen_names),
              "urls": sorted(seen_urls)
          }
          with open(prev_seen_path, "w", encoding="utf-8") as f:
              json.dump(seen_data, f)

          print(f"Hazırdır ({now_str}). Köhnə kanalların hamısı qorundu. Ümumi kanal sayı: {len(final_entries)}")
          EOF
