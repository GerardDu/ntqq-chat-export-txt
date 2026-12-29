# QQ聊天记录导出为txt文本-Win10上

//2026年12月30日

说明：win10上使用QQNT版，导出聊天记录。仅在win10上使用。

思路：使用开源工具从已登录的 QQ 进程中提取密钥，解密本机数据库，再导出为 TXT。

## 1.本机环境

win10（22H2）

QQ：9.9.39-56063

powershell7.6.11

注：我在win10上还安装了终端（微软商店安装，并设置了默认打开powershell）

注：执行下面操作前，先退出QQ并关闭。

注：QQ默认导出聊天记录为.bak，`.bak` 文件本身是加密的，无法离线解密。但导入 QQ 后，数据会进入本机的 `nt_msg.db` 数据库。QQ聊天记录存在的本机数据库是加密的。

## 2.获得key

目的：获取并执行windows_ntqq_get_key.ps1，将在终端自动启动QQ，手动点击登录后，终端会打印出加密的Key。

**方法一：直接在线运行（最简单，不用管文件在哪）**

复制下面这行命令到 PowerShell 里回车，它会自动下载并执行脚本：

```powershell
irm https://raw.githubusercontent.com/QQBackup/qq-win-db-key/master/scripts/windows/ntqq/windows_ntqq_get_key.ps1 | iex
```

如果提示执行策略限制，先运行这句再试：

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

**方法二：先下载脚本，再运行**--我用

1. 在浏览器打开这个链接，把脚本保存到桌面（或任意你记得住的文件夹）：
   `https://raw.githubusercontent.com/QQBackup/qq-win-db-key/master/scripts/windows/ntqq/windows_ntqq_get_key.ps1`

2. 在 PowerShell 里用 `cd` 切换到脚本所在的文件夹，例如：

   ```powershell
   cd C:\Users\你的用户名\Desktop
   注：我放在D盘下，路径无中文
   ```

3. 再执行：

   ```powershell
   .\windows_ntqq_get_key.ps1
   ```

成功获取key后输出如下图：

<img src="images/成功获取key.png" alt="成功获取key.png">

## 3.下载工具包并安装环境

地址：https://github.com/QQBackup/nt_msg_db_util

克隆仓库到本地，比如我将它放在D盘下，如D:\nt_msg_db_util

```
git clone https://github.com/QQBackup/nt_msg_db_util.git
```

之后打开，终端定位到该文件夹下，执行如下：

```
1.安装uv
irm https://astral.sh/uv/install.ps1 | iex

2.重启终端

3.安装python-dotenv
uv add python-dotenv

4.安装项目依赖
python -m pip install -r requirements.txt
```

## 4.找到本地数据库并解密

QQ的聊天数据会写入本机数据库。路径通常在：
`%USERPROFILE%\Documents\Tencent Files\<QQ号>\nt_qq\nt_db\nt_msg.db`

将nt_msg.db复制到nt_msg_db_util目录下（比如我的目录是D:\nt_msg_db_util）。

修改脚本内容，用文本编辑器打开nt_msg_db_util目录下的1.decrypt.py文件。修改如下：

<img src="images/修改脚本中的数据库位置和key.png" alt="修改脚本中的数据库位置和key.png">

执行脚本

```
uv run python 1.decrypt.py
```

运行过程如下：

<img src="images/安装环境并运行解密脚本.png" alt="安装环境并运行解密脚本.png">

重点是获得这个输出文件：nt_msg_plain.db，解密后的nt_msg_db_util目录中内容如下：

<img src="images/获得解密后文件.png" alt="获得解密后文件.png">

注：此时，就可以用本地数据库管理工具，如DBX，打开并查看nt_msg_plain.db中的内容了。

## 5.（了解）DBX打开解密后的表

前面已经将将 QQ 的加密数据库 `nt_msg.db` 解密成了可以直接读取的 `nt_msg_plain.db`。其中，NTQQ 数据库中有一张专门记录最近聊天对象的表：recent_contact_v3_table，和某个人最近的聊天表：c2c_msg_table，用数据库管理软件DBX打开解密后的聊天表，显示如下：

<img src="images/数据库管理软件DBX打开解密后的聊天表.png" alt="数据库管理软件DBX打开解密后的聊天表.png">

根据数据库结构分析，该表有几个关键字段：

| 字段    | 含义                    |
| ------- | ----------------------- |
| `40001` | 消息唯一 ID             |
| `40027` | 本地会话 ID             |
| `40030` | 对方 QQ 号              |
| `40033` | 消息发送者 QQ 号        |
| `40050` | 消息时间戳              |
| `40093` | 发送者昵称              |
| `40800` | 消息内容，Protobuf 格式 |

假设你想查询 QQ 号为 `123456789` 的联系人的聊天记录：

```
SELECT
    "40001",
    "40027",
    "40030",
    "40033",
    "40050",
    "40093",
    "40800"
FROM c2c_msg_table
WHERE "40030" = 123456789
ORDER BY "40050" DESC;
```

这里有一个关键问题：

`40800` **并不是普通文本，而是 Protobuf 编码的数据。**

所以，即使你在 DBX 中看到了消息记录，也不代表已经完成了聊天内容的解码。直接导出 CSV 可能只会得到一列二进制数据。

## 6.解析Protobuf 数据

nt_msg_db_util目录中有一个的文件：

```
3.export.py
```

它的作用就是：

- 读取 `nt_msg_plain.db`。
- 解析 `c2c_msg_table` 中的 `40800` Protobuf 数据。
- 同时解析群聊消息。
- 将解析结果保存到一个新的 SQLite 数据库 `nt_msg_export.db`。
- 提取已经解码的文本到 `text` 字段。

前面已经安装了nt_msg_db_util项目环境，此刻执行该脚本：

```
python 3.export.py
```

执行后获得nt_msg_export.db文件。用 DBX打开：

```
nt_msg_export.db
```

会发现里面新增了两张重要的表：

| 表名             | 内容             |
| ---------------- | ---------------- |
| `c2c_messages`   | 已解析的私聊消息 |
| `group_messages` | 已解析的群聊消息 |

其中 `c2c_messages` 的 `text` 字段就是解码后的文本内容。

例如，想查询 QQ 号为 `123456789` 的聊天记录：

```
SELECT
    datetime(timestamp, 'unixepoch', 'localtime') AS 时间,
    CASE
        WHEN direction = 0 THEN '对方'
        WHEN direction IN (1, 2) THEN '我'
        ELSE '系统'
    END AS 发送者,
    text AS 消息内容
FROM c2c_messages
WHERE peer_qq = 123456789
ORDER BY timestamp DESC;
```

执行后就能看到解码后的文字消息。

<img src="images/数据库管理软件DBX打开解密后的聊天表2.png" alt="数据库管理软件DBX打开解密后的聊天表2.png">

## 7.导出并还原聊天记录为txt

假如想要的txt格式如下：

注：不包含图片、语音，表情包等，

```
联系人：张三
QQ号：123456789
导出时间：2026-12-30

2026-12-28 20:15:32  我：
今天有空吗？

2026-12-28 20:16:08  张三：
有，怎么了？

2026-12-28 20:17:21  我：
想和你讨论一件事。

2026-12-28 20:19:29 张三：
[非文本消息或未提取到文本]
```

在nt_msg_db_util下新建文件export_txt.py，写入如下代码：

注：修改QQ号码，为待导出的QQ号码。

注：下面这个程序，会导出所有时间的聊天记录。

```python
import sqlite3
from datetime import datetime

DB_PATH = r"./nt_msg_export.db"
OUTPUT_PATH = r"./导出为txt聊天记录.txt"

# 修改为你要导出的 QQ 号码
TARGET_QQ = 123456789

conn = sqlite3.connect(DB_PATH)

sql = """
SELECT timestamp, direction, text
FROM c2c_messages
WHERE peer_qq = ?
ORDER BY timestamp ASC
"""

rows = conn.execute(sql, (TARGET_QQ,)).fetchall()

with open(OUTPUT_PATH, "w", encoding="utf-8-sig") as f:
    for timestamp, direction, text in rows:

        time_str = datetime.fromtimestamp(
            timestamp
        ).strftime("%Y-%m-%d %H:%M:%S")

        if direction == 0:
            sender = "对方"
        elif direction in (1, 2):
            sender = "我"
        else:
            sender = "系统"

        content = text if text else "[非文本消息或未提取到文本]"

        f.write(f"[{time_str}] {sender}：\n")
        f.write(content + "\n\n")

conn.close()

print(f"导出完成，共处理 {len(rows)} 条消息。")
print(f"文件位置：{OUTPUT_PATH}")
```

运行程序

```
python export_txt.py
```

之后当前文件夹下会出现“导出txt聊天记录.txt”，打开即是聊天内容。

注：**一个额外建议：** 你不必只导出某个人的聊天记录。既然已经有完整数据库，可以先把所有私聊和群聊全部解析成结构化数据库，之后再按联系人、日期、关键词进行筛选。

这样以后想回顾某个人的聊天记录、搜索历史对话，甚至将聊天记录交给 AI 做分析，都不需要重新解密和解析。

注：修改export_txt.py，获取指定一段时间，或某一天的聊天记录。

```python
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


def date_to_timestamp(date_text):
    """将 YYYY-MM-DD 转换为当天 00:00:00 的 Unix 时间戳。"""
    return int(datetime.strptime(date_text, "%Y-%m-%d").timestamp())


def main():
    conditions = ["peer_qq = ?"]
    params = [TARGET_QQ]

    if START_DATE:
        start_ts = date_to_timestamp(START_DATE)
        conditions.append("timestamp >= ?")
        params.append(start_ts)

        # 结束日期为空时，默认只导出开始日期当天
        end_date = END_DATE or START_DATE
        end_ts = date_to_timestamp(
            (datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1))
            .strftime("%Y-%m-%d")
        )
        conditions.append("timestamp < ?")
        params.append(end_ts)
    elif END_DATE:
        raise ValueError("填写 END_DATE 时，也必须填写 START_DATE。")

    sql = f"""
    SELECT timestamp, direction, text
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
        for timestamp, direction, text in rows:
            time_str = datetime.fromtimestamp(timestamp).strftime(
                "%Y-%m-%d %H:%M:%S"
            )

            if direction == 0:
                sender = "对方"
            elif direction in (1, 2):
                sender = "我"
            else:
                sender = "系统"

            content = text if text else "[非文本消息或未提取到文本]"

            f.write(f"[{time_str}] {sender}：\n")
            f.write(str(content) + "\n\n")

    print(f"导出完成，共导出 {len(rows)} 条消息。")
    print(f"文件位置：{OUTPUT_PATH}")


if __name__ == "__main__":
    main()

```



## 8.修改为按日期导出txt并标注多媒体信息

注：目前仅能准确标注语音、图片、位置等。

```python
import json
import os
import sqlite3
from datetime import datetime, timedelta

# ==================== 配置区域 ====================

DB_PATH = r"D:\QQData\nt_msg_export.db"
OUTPUT_PATH = r"D:\QQData\聊天记录.txt"

# 要导出的联系人 QQ 号
TARGET_QQ = 123456789

# 日期范围，格式：YYYY-MM-DD
# 只填写 START_DATE：导出这一天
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

```

