import json
import os
import sqlite3
from datetime import datetime, timedelta

# ==================== 配置区域 ====================

DB_PATH = r"./nt_msg_export.db"
OUTPUT_PATH = r"./聊天记录.txt"

# 要导出的联系人 QQ 号
TARGET_QQ = 123456789

# 日期范围，格式：YYYY-MM-DD
# 只填写 START_DATE：导出这一天，此时 END_DATE = None
# 同时填写 START_DATE 和 END_DATE：导出包含首尾日期的区间
# 两者都设为 None：导出全部记录
START_DATE = "2026-12-01"
END_DATE = "2026-12-30"

# ==================================================

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}
VOICE_EXTS = {".silk", ".amr"}
AUDIO_EXTS = {".wav", ".mp3", ".aac", ".m4a", ".ogg", ".opus", ".flac"}


def date_to_timestamp(date_text):
    return int(datetime.strptime(date_text, "%Y-%m-%d").timestamp())


def get_extension(data):
    filename = str(
        data.get("filename")
        or data.get("file_name")
        or data.get("fileName")
        or ""
    )
    ext = str(data.get("ext") or "")
    return (
        os.path.splitext(filename)[1]
        or (("." + ext.lstrip(".")) if ext else "")
    ).lower()


def classify_object(data):
    """
    根据 content JSON 中的结构识别消息。
    针对用户提供的实际数据库样本：
    {"uid":"","nickname":"","remark":null,"type":"contact"}
    实际对应语音消息，因此将这组特征映射为语音；
    其他 contact 结构仍标记为联系人名片。
    """
    if not isinstance(data, dict):
        return None

    node_type = str(data.get("type") or "").strip().lower()

    # 位置分享/位置卡片：你提供的样本是 type=forward，
    # meta.app=com.tencent.map，meta.view=LocationShare。
    if node_type == "forward":
        meta = data.get("meta") or {}
        if isinstance(meta, dict):
            inner_meta = meta.get("meta") or {}
            location_info = (
                inner_meta.get("Location.Search")
                if isinstance(inner_meta, dict)
                else None
            )
            if (
                meta.get("app") == "com.tencent.map"
                or meta.get("view") == "LocationShare"
                or isinstance(location_info, dict)
            ):
                location_name = ""
                if isinstance(location_info, dict):
                    location_name = (
                        location_info.get("name")
                        or location_info.get("address")
                        or ""
                    )
                prompt = str(meta.get("prompt") or "").strip()
                if not location_name and prompt:
                    location_name = prompt.strip("[]")
                return f"[位置消息：{location_name}]" if location_name else "[位置消息]"

        # 其他 forward 类型不误判为位置
        return "[转发消息]"

    # 用户已确认：空 uid、空 nickname、remark 为 null 的 contact 实际是语音消息
    if (
        node_type == "contact"
        and str(data.get("uid") or "").strip() == ""
        and str(data.get("nickname") or "").strip() == ""
        and data.get("remark") is None
    ):
        return "[语音消息]"

    # 先识别显式语音类型
    voice_words = (
        "voice", "ptt", "record", "silk", "amr",
        "语音", "语音消息", "语音文件"
    )
    if any(word in node_type for word in voice_words):
        return "[语音消息]"

    # 通话类型（仅在 JSON 明确包含相应类型时标记）
    call_words = (
        "video_call", "videocall", "voice_call",
        "audiocall", "视频通话", "语音通话"
    )
    if any(word in node_type for word in call_words):
        return "[视频通话/语音通话]"

    # 表情类型
    sticker_words = ("sticker", "emoji", "face", "mface", "marketface", "表情")
    if any(word in node_type for word in sticker_words):
        return "[表情包消息]"

    # 图片：若有 text_fallback（例如 [拜拜]），优先作为带文字说明的表情标注
    if node_type in {"image", "picture", "photo"}:
        fallback = str(data.get("text_fallback") or "").strip()
        if fallback:
            return f"[表情包消息：{fallback}]"
        return "[图片消息]"

    if any(word in node_type for word in ("video", "视频")):
        return "[视频文件]"

    # 根据文件扩展名识别
    ext = get_extension(data)
    if ext in VOICE_EXTS:
        return "[语音消息]"
    if ext in IMAGE_EXTS:
        fallback = str(data.get("text_fallback") or "").strip()
        return f"[表情包消息：{fallback}]" if fallback else "[图片消息]"
    if ext in VIDEO_EXTS:
        return "[视频文件]"
    if ext in AUDIO_EXTS:
        return "[音频文件]"

    # 只有非空联系人信息才按联系人名片处理
    if node_type == "contact":
        nickname = (
            str(data.get("nickname") or "").strip()
            or str(data.get("remark") or "").strip()
            or str(data.get("uid") or "").strip()
        )
        return f"[联系人名片：{nickname}]" if nickname else "[联系人名片]"

    filename = (
        data.get("filename")
        or data.get("file_name")
        or data.get("fileName")
    )
    if filename:
        return f"[文件消息：{filename}]"

    return None


def extract_content_labels(content_text):
    """解析 content JSON；mixed 消息按 segments 顺序保留文字和媒体标记。"""
    if not content_text:
        return []

    try:
        obj = json.loads(content_text)
    except (json.JSONDecodeError, TypeError):
        return []

    results = []

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
            return

        if not isinstance(node, dict):
            return

        segments = node.get("segments")
        if isinstance(segments, list):
            for segment in segments:
                walk(segment)
            return

        node_type = str(node.get("type") or "").strip().lower()

        if node_type == "text" and node.get("text"):
            results.append(str(node["text"]))
            return

        label = classify_object(node)
        if label:
            results.append(label)
            return

        if node.get("text"):
            results.append(str(node["text"]))

    walk(obj)
    return results


def main():
    conditions = ["peer_qq = ?"]
    params = [TARGET_QQ]

    if START_DATE:
        start_ts = date_to_timestamp(START_DATE)
        conditions.append("timestamp >= ?")
        params.append(start_ts)

        end_date = END_DATE or START_DATE
        end_ts = date_to_timestamp(
            (datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        )
        conditions.append("timestamp < ?")
        params.append(end_ts)
    elif END_DATE:
        raise ValueError("填写 END_DATE 时，也必须填写 START_DATE。")

    sql = f"""
    SELECT timestamp, direction, msg_type, content_type, text, content
    FROM c2c_messages
    WHERE {" AND ".join(conditions)}
    ORDER BY timestamp ASC
    """

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    with open(OUTPUT_PATH, "w", encoding="utf-8-sig") as f:
        for timestamp, direction, msg_type, content_type, text, content in rows:
            time_str = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")

            if direction == 0:
                sender = "对方"
            elif direction in (1, 2):
                sender = "我"
            else:
                sender = "系统"

            parts = extract_content_labels(content)

            if not parts and text:
                parts = [str(text)]

            if not parts:
                parts = [
                    f"[其他非文本消息：msg_type={msg_type}, content_type={content_type}]"
                ]

            f.write(f"[{time_str}] {sender}：\n")
            f.write("\n".join(parts) + "\n\n")

    print(f"导出完成，共导出 {len(rows)} 条消息。")
    print(f"文件位置：{OUTPUT_PATH}")


if __name__ == "__main__":
    main()
