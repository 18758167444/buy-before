"""All sample cases and comments below are fictional demo content."""
from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash


def seed_database(connection):
    if connection.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        return
    with connection:
        for i, name in enumerate(['林同学', '陈同学', '周同学'], 1):
            connection.execute('INSERT INTO users (id,username,name,password_hash) VALUES (?, ?, ?, ?)',
                               (i, f'demo{i}', name, generate_password_hash('ThinkFirst2026!')))
        cases = [
            (1, '开学想买平板，真的能告别纸质笔记吗？', 2799, 3500, '上课记笔记、阅读课程 PDF，偶尔画流程图。', '已经有笔记本电脑，担心平板最终只用来看剧。', '先用纸笔一个月，或借同学的平板试一周。', '数码设备', 'considering', '', ''),
            (2, '每天泡图书馆，千元降噪耳机值得吗？', 1299, 1500, '在图书馆和通勤时减少环境噪声。', '普通耳机还能用，降噪能改善多少专注度？', '先试泡棉耳塞，去线下试戴再决定。', '数码设备', 'considering', '', ''),
            (3, '宿舍四个人一起买投影仪，靠谱吗？', 1599, 1800, '周末和室友一起看电影。', '房间不够暗，还要协调作息和摆放位置。', '用现有电脑外接显示器，或去学校放映厅。', '宿舍生活', 'paused', '先问清宿舍用电和作息安排，开学后再讨论。', ''),
            (1, '买了入门咖啡机，算下来到底省钱吗？', 699, 800, '早课前自己做咖啡，替代每天的外卖。', '不知道清洗麻不麻烦，也怕热情只有一周。', '挂耳咖啡或食堂咖啡，先记录一个月开销。', '宿舍生活', 'bought', '确认宿舍用电规定后购入，每周使用四次。', '【虚构示例】使用两周，清洗比想象中麻烦。适合愿意维护的人，省钱还需要长期观察。'),
            (2, '第一把机械键盘：颜值会影响学习效率吗？', 399, 500, '写代码和日常打字，想改善手感。', '主要被外观吸引，现有键盘并没有故障。', '去实体店试轴，先给现有键盘清洁。', '学习用品', 'skipped', '试用后发现提升有限，决定把预算留给课程和书。', ''),
            (3, '想记录周末骑行，要不要买运动相机？', 2199, 2500, '记录骑行路线和旅行片段。', '手机也能拍，后期剪辑可能没有时间。', '先用手机完成三支短片，再考虑专门设备。', '兴趣爱好', 'considering', '', ''),
        ]
        now = datetime.now(timezone.utc)
        for index, case in enumerate(cases, 1):
            stamp = (now - timedelta(hours=index * 5)).isoformat()
            connection.execute('''INSERT INTO posts
                (author_id,title,price,budget,purpose,reason,alternatives,category,status,decision_reason,feedback,is_demo,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,1,?,?)''', (*case, stamp, stamp))
        comments = [
            (1, 2, '【示例】我用过一学期，阅读 PDF 很方便，但课堂速记还是纸笔快。先借用再决定。', 'wait', 'used', 1),
            (1, 3, '【示例】你的专业有没有必须手写批注的课程？先列出一周的具体使用场景。', 'question', 'not_used', 0),
            (2, 1, '【示例】建议试戴半小时，夹头和耳闷比参数更影响长期使用。', 'wait', 'used', 1),
            (2, 3, '【示例】也可以先用便宜耳塞试试，确认环境噪声是不是主要问题。', 'alternative', 'not_used', 0),
            (3, 1, '【示例】我用过类似产品，白天画面偏淡，宿舍还需要考虑风扇噪声。', 'wait', 'used', 0),
            (4, 2, '【示例】如果已经稳定每天喝，且愿意清洗，可以按每杯成本比较。', 'buy', 'used', 1),
            (5, 3, '【示例】安静键盘更适合宿舍，声音也要征求室友意见。', 'alternative', 'used', 0),
            (6, 2, '【示例】先完成手机拍摄和剪辑流程，能坚持再升级器材。', 'wait', 'not_used', 0),
        ]
        for p, a, body, stance, experience, helpful in comments:
            connection.execute('''INSERT INTO comments
                (post_id,author_id,body,stance,experience,helpful,is_demo,created_at)
                VALUES (?,?,?,?,?,?,1,?)''', (p, a, body, stance, experience, helpful, now.isoformat()))
