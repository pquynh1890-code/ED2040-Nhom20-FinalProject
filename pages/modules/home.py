import streamlit as st


def render() -> None:
    st.html(
        """
        <section class="hero">
          <div class="hero-kicker">✦ HỌC TẬP • KHÁM PHÁ • CHINH PHỤC ✦</div>
          <h1>Chào mừng đến với <span>EDUQUEST</span></h1>
          <p class="hero-copy">
            Biến mỗi lớp học thành một thế giới phiêu lưu. Cùng xây dựng nhân vật,
            hoàn thành nhiệm vụ và chinh phục tri thức mỗi ngày.
          </p>
          <div class="hero-badge">✧ PREMIUM RPG CLASSROOM ✧</div>
        </section>
        """
    )

    st.html('<div class="section-heading">BẢN ĐỒ HỆ THỐNG</div>')
    modules = [
        ("📚", "Quản lý lớp học", "Tổ chức lớp, môn học và hành trình học tập."),
        ("🛡️", "Nhân vật RPG", "Tạo anh hùng và theo dõi cấp độ phát triển."),
        ("🗡️", "Nhiệm vụ", "Giao mục tiêu, tích lũy kinh nghiệm, nhận thưởng."),
        ("🎮", "Game học tập", "Biến kiến thức thành những thử thách thú vị."),
        ("💎", "Knowledge Store", "Khám phá kho vật phẩm và tri thức."),
    ]
    cards = "".join(
        f"""
        <article class="module-card">
          <div class="module-icon">{icon}</div>
          <h3>{title}</h3>
          <p>{description}</p>
          <div class="card-foot">KHÁM PHÁ HỆ THỐNG <span>↗</span></div>
        </article>
        """
        for icon, title, description in modules
    )
    st.html(f'<div class="module-grid">{cards}</div>')

    st.html(
        """
        <div class="welcome-note">
          <div class="note-mark">✦</div>
          <div>
            <strong>Hành trình của bạn bắt đầu từ đây</strong>
            <p>Chọn một mục trong thanh điều hướng để bước vào thế giới EDUQUEST.</p>
          </div>
        </div>
        """
    )
