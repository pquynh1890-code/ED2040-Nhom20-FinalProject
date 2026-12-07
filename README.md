# EDUQUEST

EDUQUEST là giao diện khởi đầu cho website quản lý lớp học kết hợp trải nghiệm nhập vai RPG, được xây dựng bằng Python, Streamlit và SQLite.

## Tính năng hiện có

- Trang chủ phong cách Premium RPG với bảng màu xanh navy, vàng kim và tím.
- Đăng nhập bằng email và mật khẩu, đăng xuất, cùng đăng ký công khai cho Student, Teacher và Activity Organizer.
- Mật khẩu lưu bằng PBKDF2-HMAC-SHA256 với salt riêng cho từng tài khoản.
- Script riêng `create_administrator.py` tạo Administrator đầu tiên; ứng dụng không tự khởi tạo admin lúc chạy.
- Bốn vai trò Administrator, Teacher, Activity Organizer và Student; quyền truy cập trang được lọc theo vai trò và trạng thái phê duyệt.
- Teacher và Activity Organizer chỉ được đăng nhập sau khi Administrator phê duyệt; yêu cầu bị từ chối không thể đăng nhập.
- Dashboard riêng theo vai trò; Administrator có thể duyệt yêu cầu, tạo tài khoản, đổi vai trò và tạm ngưng tài khoản.
- Thanh điều hướng bên trái cho các khu vực học tập.
- Quản lý lớp học theo vai trò: Teacher tạo/sửa/đóng lớp và quản lý thành viên; Student tham gia/rời lớp bằng mã; Administrator tìm kiếm và quản lý toàn hệ thống.
- Các lớp có mã lớp riêng, mã tham gia ngẫu nhiên duy nhất và số thành viên; lớp chỉ được xóa khi đã đóng và không còn thành viên.
- Quest System lưu nhiệm vụ theo lớp hoặc sự kiện, hỗ trợ cá nhân/nhóm, hướng dẫn, hạn nộp, độ khó, liên kết tài liệu, nộp bài và chấm kết quả.
- Teacher chỉ giao nhiệm vụ cho lớp mình quản lý. Organizer chỉ dùng sự kiện do Administrator phân quyền; quyền tạo nhiệm vụ, chấm và cấp thưởng được kiểm tra ở tầng SQLite/service.
- Student nhận nhiệm vụ theo lớp/sự kiện đã tham gia, lập/nhập mã nhóm, nộp câu trả lời hoặc liên kết bài làm và xem trạng thái.
- XP/GP chỉ cộng sau khi xác nhận hoàn thành. Sổ thưởng có khóa duy nhất theo bài nộp/người nhận; XP tích lũy mỗi 100 điểm tăng một cấp.
- Cửa hàng RPG dùng chung ví GP từ nhiệm vụ và trò chơi; Student tìm kiếm/lọc huy hiệu, danh hiệu, khung/nền hồ sơ, gợi ý và vé thử thách theo danh mục, độ hiếm và trạng thái bán. Giao dịch có hộp xác nhận, kiểm tra số dư/tồn kho phía service và khóa idempotency để không trừ GP hai lần.
- Knowledge Store cung cấp thư viện học liệu riêng, không dùng bảng vật phẩm/kho đồ RPG. Teacher quản lý học liệu của mình, Administrator quản lý toàn hệ thống, Student truy cập tài liệu đã xuất bản theo phạm vi lớp; hỗ trợ PDF, DOCX, PPTX, XLSX, PNG, JPEG và WebP tối đa 20 MB.
- Tệp học liệu được kiểm tra phần mở rộng, MIME và nội dung rồi lưu dưới dạng BLOB trong SQLite, không nhận đường dẫn lưu tùy ý. Tài liệu miễn phí, mở khóa theo ngưỡng XP không bị trừ, hoặc mua bằng GP; quyền lớp học, lịch sử mở khóa và lượt tải được kiểm tra/lưu tại service.
- Tích hợp AI cho Knowledge Store hiện chưa được cấu hình; ứng dụng không gửi nội dung tài liệu ra dịch vụ bên ngoài. Khi có provider được cấu hình rõ ràng, tóm tắt và câu hỏi gợi ý vẫn cần Teacher duyệt trước khi sử dụng.
- Phần thưởng có ảnh PNG/JPEG/WebP được chuẩn hóa và lưu trong SQLite, giá mua được lưu thành lịch sử bất biến; hỗ trợ giới hạn số lượng, vật phẩm mua một lần hoặc nhiều lần, kho đồ, trang bị một huy hiệu/danh hiệu/khung/nền và tháo trang bị.
- Administrator có thể thêm/sửa/ẩn vật phẩm, quản lý giá, ảnh, độ hiếm, danh mục và tồn kho; vật phẩm đã có giao dịch không bị xóa mất lịch sử. Teacher chỉ xem huy hiệu của sinh viên trong lớp mình, không có quyền sửa GP hoặc quản lý cửa hàng.
- Huy hiệu thành tích tự cấp một lần theo mốc hoàn thành nhiệm vụ/lượt chơi và thành tích Quiz/Dungeon/Boss; kết quả được lưu trong SQLite và được tính lại an toàn khi mở cửa hàng/khu vực thành tích.
- Daily, Weekly, Team, Challenge và Treasure Quest được lưu thành các loại nhiệm vụ để dùng trong Game Center.
- Quiz Battle hỗ trợ Quiz Arena, Team Battle và Boss Challenge; giáo viên tạo câu hỏi một/nhiều đáp án, đúng/sai hoặc nối cặp, chọn độ khó câu hỏi, giao cho lớp và đặt thời gian tham gia.
- Game Center hiện hỗ trợ đủ năm chế độ: Quiz Battle, Team Battle, Boss Challenge, Memory Match và Dungeon Challenge. Teacher tạo trò chơi cho lớp; Activity Organizer có thể tạo trò chơi cho sự kiện được cấp quyền. Câu hỏi, phân quyền, lượt chơi, kết quả và XP/GP dùng chung dịch vụ Quiz hiện có.
- Memory Match tạo bàn thẻ xáo trộn từ câu hỏi trắc nghiệm hoặc các cặp nối; hệ thống lưu lượt lật, cặp đã ghép và tiến độ trong SQLite. Dungeon Challenge có sinh lực người chơi/quái vật, câu đúng gây sát thương, câu sai làm mất sinh lực và trận kết thúc khi thắng, hết sinh lực hoặc hết giờ.
- Game Center cho Student xem trò chơi được giao, tiếp tục lượt đang làm, kết quả, lịch sử và bảng xếp hạng; Teacher xem lượt hoàn thành, điểm trung bình, tỷ lệ đúng và phần thưởng. Trò chơi đã xuất bản có thể tạm dừng/tiếp tục; lượt đang chạy và đồng hồ được bảo toàn. Trạng thái trò chơi được kiểm tra trong service, còn phần thưởng có khóa duy nhất theo lượt chơi.
- Leaderboard tổng hợp trực tiếp hồ sơ XP/GP, giao dịch nhiệm vụ, lượt Quiz/Game đã kết thúc và huy hiệu thành tích; hỗ trợ toàn thời gian, tuần, tháng và kỳ học/mùa tùy chọn theo ngày.
- Student xem bảng toàn hệ thống hoặc lớp đã tham gia; Teacher chỉ xem lớp mình phụ trách; Activity Organizer chỉ xem người tham gia và đóng góp trong sự kiện của mình; Administrator xem toàn hệ thống, lớp hoặc sự kiện. Hồ sơ công khai không gửi email.
- Top 3 được làm nổi bật và nhận danh hiệu tuần/tháng được lưu idempotent sau khi kỳ kết thúc. Lịch sử thứ hạng và thông báo khi cải thiện thứ hạng được lưu trong SQLite; leaderboard không tự cộng XP/GP và không tạo ví mới.
- Knowledge Puzzle và Brain Race chưa nằm trong giai đoạn triển khai này; chưa hiển thị như trò chơi có thể chơi.
- Quiz Battle hỗ trợ nhập hàng loạt tối đa 100 câu từ văn bản, xem trước/chỉnh sửa câu lỗi, nhận diện đáp án theo cú pháp rõ ràng và lưu lô một lần vào SQLite. Độ khó được lưu cùng câu hỏi; quyền giáo viên được xác thực tại service.
- Sinh viên có thể bắt đầu hoặc tiếp tục lượt đang làm, trả lời theo đồng hồ lưu trong SQLite, xem kết quả/xếp hạng và lịch sử; lượt trả lời lặp không cộng điểm hoặc phần thưởng lần hai.
- Quiz Battle ghi XP/GP vào cùng hồ sơ nhân vật hiện có, lưu sổ thưởng riêng có khóa duy nhất theo lượt chơi và cấp huy hiệu thành tích; trang Nhân vật và sổ thưởng Administrator hiển thị cả giao dịch Quest lẫn Quiz Battle.
- Character Creator tạo một nhân vật chibi cho mỗi sinh viên, ghép từ 308 lớp PNG RGBA đồng bộ trên cùng khung 384 × 512; có tối thiểu 6 tông da, 5 khuôn mặt, 6 kiểu mắt, 6 kiểu miệng, 5 biểu cảm, 10 kiểu tóc, 8 màu tóc, 10 áo, 8 quần/váy và 8 kiểu giày.
- Tủ đồ lưu vật phẩm theo tài khoản, hỗ trợ mua bằng GP trong một giao dịch SQLite, tự mở khóa vật phẩm theo cấp/huy hiệu Quiz Battle và ghi lại lịch sử mua/mở khóa.
- Giáo viên chỉ xem nhân vật của sinh viên trong lớp mình; Đơn vị tổ chức chỉ xem người tham gia của sự kiện khi Administrator cấp quyền riêng; Administrator quản lý danh mục và tài nguyên hình ảnh.
- Nhân vật và cấp độ được hiển thị trên Dashboard, Quest Board, Quiz Battle và bảng xếp hạng; trang Character Creator có sáu tab, bốn bộ Warrior/Mage/Archer/Healer với trang phục và vũ khí riêng, zoom xem trước, thử từng món, phối ngẫu nhiên theo vật phẩm đã sở hữu, lưu hoặc đặt lại bản thử và tải lại nhân vật sau khi đăng nhập lại.
- Administrator giám sát trận đấu, đóng hoặc tạm khóa nội dung và xử lý báo cáo. Mã đáp án không được gửi xuống giao diện sinh viên trước khi trả lời hoặc hoàn tất theo chế độ phản hồi.
- Các trang Nhân vật RPG, Game học tập và Knowledge Store (thư viện học liệu và cửa hàng RPG là hai khu vực riêng).
- SQLite tự khởi tạo schema tài khoản, lớp học, nhiệm vụ, Quiz Battle và thư viện học liệu trong cùng cơ sở dữ liệu `eduquest.db`; migration học liệu chỉ tạo các bảng mới, không tạo tài khoản, lớp, đề thi hoặc kết quả mẫu.
- Tạo và xem danh sách lớp học được lưu trong cơ sở dữ liệu.

Các lớp được tạo trước khi có chức năng sở hữu lớp được giữ nguyên, chuyển sang trạng thái đóng và không tự gán cho tài khoản giả. Administrator có thể gán một Teacher đang hoạt động làm giáo viên phụ trách rồi mở lớp nếu cần.
Các nhiệm vụ cũ cũng được giữ nguyên nhưng chuyển sang trạng thái lưu trữ; migration chỉ bổ sung schema, không tạo tài khoản, lớp, sự kiện hoặc nhiệm vụ mẫu. Tài liệu nhiệm vụ hiện được đính kèm bằng nội dung hướng dẫn và liên kết HTTP(S), không tải tệp lên máy chủ.

## Chạy ứng dụng

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

Sau khi chạy, mở địa chỉ local do Streamlit hiển thị trong terminal (thường là `http://localhost:8501`).

## Khởi tạo quản trị viên đầu tiên

Đăng ký công khai chỉ cho phép Student, Teacher hoặc Activity Organizer; không có Administrator. Student được kích hoạt ngay, còn Teacher và Activity Organizer cần quản trị viên phê duyệt. Để tạo Administrator đầu tiên, mở PowerShell tại thư mục dự án và chạy:

```powershell
.\.venv\Scripts\Activate.ps1
python create_administrator.py
```

Script hỏi tên đăng nhập, email, mật khẩu và xác nhận mật khẩu. Mật khẩu được nhập không hiển thị trên màn hình và chỉ lưu dưới dạng PBKDF2-HMAC-SHA256. Không có mật khẩu mặc định. Nếu SQLite đã có Administrator, script không tạo tài khoản khác. Script dùng cùng cơ sở dữ liệu ứng dụng (`eduquest.db` mặc định); nếu ứng dụng đang dùng `EDUQUEST_DATABASE_PATH`, hãy đặt biến môi trường đó trỏ đến đúng tệp trước khi chạy script.

Sau khi script báo tạo thành công, chạy (hoặc quay lại) ứng dụng bằng `python -m streamlit run main.py`, rồi đăng nhập bằng **email và mật khẩu** vừa nhập. Mở mục **Yêu cầu đăng ký** ở thanh điều hướng để duyệt yêu cầu của Giáo viên hoặc Đơn vị tổ chức. Không cần biến môi trường bootstrap Administrator.

Quyền truy cập: Administrator và Teacher có thể mở tất cả khu vực học tập; Activity Organizer và Student có thể mở Nhân vật RPG, Nhiệm vụ, Game học tập và trang Knowledge Store. Riêng thư viện học liệu chỉ dành cho Administrator, Teacher và Student; Activity Organizer không được cấp quyền quản lý học liệu hoặc thao tác cửa hàng RPG. Quản trị tài khoản và phân quyền sự kiện chỉ dành cho Administrator.

## Kiểm thử tự động

Chạy kiểm thử tự động:

```powershell
python -m unittest discover -s tests -v
```

Các bài kiểm thử dùng SQLite tạm để kiểm tra xác thực, quản lý lớp, migration, phân quyền nhiệm vụ theo lớp/sự kiện, cá nhân/nhóm, nộp và chấm bài, sổ thưởng, chống cộng thưởng trùng, XP/GP, Knowledge Store (mua đủ/thiếu GP, khóa lặp giao dịch, tồn kho, ảnh, kho đồ, trang bị, lịch sử và quyền), huy hiệu tự cấp, Quiz Battle, Memory Match, Dungeon Challenge và Character Creator. Không thay đổi tài khoản hoặc dữ liệu thật khi chạy bộ kiểm thử.

## Kiểm thử thủ công Quest System theo vai trò

1. Administrator phê duyệt Teacher, Activity Organizer và Student; bảo đảm Teacher có một lớp đang mở, Student tham gia lớp qua mã.
2. Teacher tạo nhiệm vụ cho một hoặc nhiều lớp, đặt loại/phân loại/độ khó/hạn/XP/GP; mở **Tiến độ** để xem người nhận và chấm bài.
3. Student mở **Quest Board**, nhận nhiệm vụ cá nhân, nộp nội dung hoặc liên kết; trạng thái hiển thị đã nộp/hoàn thành/quá hạn theo tiến độ và hạn.
4. Teacher xác nhận hoàn thành để cấp thưởng hoặc yêu cầu chỉnh sửa. Kiểm tra trang **Nhân vật RPG** để xem XP, GP, cấp độ và lịch sử thưởng.
5. Với nhiệm vụ nhóm, Student tạo nhóm và chia sẻ mã mời; thành viên khác nhập mã; một bài nộp đại diện nhóm và khi được duyệt, mỗi thành viên hiện tại nhận một khoản thưởng.
6. Administrator tạo sự kiện và chọn quyền tạo nhiệm vụ, chấm kết quả, cấp XP/GP cho Organizer. Organizer chỉ tạo nhiệm vụ trong sự kiện được giao; Student tham gia bằng mã sự kiện.
7. Administrator có thể sửa quyền/đóng sự kiện, tìm kiếm nhiệm vụ, xem sổ XP/GP và lưu trữ/mở lại nhiệm vụ. Tài khoản không có quyền tương ứng phải bị từ chối ngay cả khi gọi thao tác dữ liệu trực tiếp.
8. Administrator thêm vật phẩm trong Knowledge Store; Student có đủ GP mua vật phẩm, kiểm tra số dư giảm đúng giá và giao dịch xuất hiện trong lịch sử. Student thiếu GP không thể mua hoặc làm số dư âm.
9. Student mở **Nhân vật RPG**, thử thay đổi tóc, áo, quần/váy, giày và phụ kiện ở các tab; kiểm tra 5 bộ trang phục học đường, phiêu lưu, pháp sư, thể thao và thường ngày bằng nút chọn ngẫu nhiên. Mua vật phẩm bằng GP, lưu rồi đăng xuất/đăng nhập lại để xác minh nhân vật và tủ đồ được giữ nguyên. Nút Đặt lại chỉ đưa bản thử về ngoại hình ban đầu; nhấn Lưu nhân vật nếu muốn xác nhận.
10. Administrator vào **Nhân vật RPG → Quản lý danh mục** để thêm/ẩn vật phẩm. Ảnh tùy chỉnh phải là PNG RGBA trong suốt 384 × 512 px; xem [hướng dẫn tài nguyên nhân vật](assets/characters/README.md).
11. Giáo viên chỉ xem sinh viên thuộc lớp mình. Administrator bật **Được xem nhân vật của người tham gia** trong phân quyền sự kiện để Organizer xem người tham gia; thử tắt quyền hoặc dùng tài khoản ngoài phạm vi để xác minh bị từ chối.

Ứng dụng không tự tạo tài khoản hoặc lớp mẫu.

## Kiểm thử thủ công Cửa hàng RPG theo vai trò

1. Administrator mở **Knowledge Store → Cửa hàng RPG → Quản lý cửa hàng → Thêm vật phẩm**, nhập tên, mô tả, giá GP, danh mục, độ hiếm, tồn kho và ảnh PNG/JPEG/WebP (tối đa 2 MB). Thử sửa thông tin, ẩn/hiện; vật phẩm đã bán chỉ được ẩn để giữ lịch sử.
2. Student nhận GP qua nhiệm vụ hoặc trò chơi; vào **Knowledge Store → Cửa hàng RPG → Cửa hàng**, tìm/lọc theo tên, danh mục, độ hiếm và trạng thái bán. Kiểm tra giá, số dư, trạng thái hết hàng/đã sở hữu, xác nhận đổi thưởng và lịch sử sau giao dịch.
3. Thử mua khi thiếu GP, mua lại vật phẩm một lần, mua vật phẩm nhiều lần và thử tồn kho giới hạn. Tải lại trang sau giao dịch; số dư, kho đồ và lịch sử không được nhân đôi.
4. Vào **Kho đồ** để trang bị/tháo huy hiệu, danh hiệu, khung hồ sơ hoặc hình nền; tải lại trang và xác minh trạng thái được giữ. Mục **Huy hiệu** hiển thị huy hiệu tự cấp từ nhiệm vụ, trò chơi và thành tích đặc biệt.
5. Teacher mở **Knowledge Store → Thành tích lớp**, xem được sinh viên thuộc lớp của mình nhưng không thể quản lý cửa hàng hoặc sửa GP. Thử chọn lớp do giáo viên khác quản lý qua service để xác minh bị từ chối.
6. Chạy `python -m unittest discover -s tests -p test_quests.py -v` và `python -m unittest discover -s tests -p test_learning_games.py -v` để kiểm tra migration, giao dịch, tồn kho, phân quyền và huy hiệu.

## Kiểm thử thủ công Thư viện học liệu theo vai trò

1. Teacher mở **Knowledge Store → Thư viện học liệu**, tải một PDF/DOCX/PPTX/XLSX hoặc ảnh PNG/JPEG/WebP nhỏ hơn 20 MB, lưu bản nháp rồi xuất bản. Thử sửa thông tin, thay tệp, ẩn và tìm theo tên/chủ đề/người đăng.
2. Teacher chọn một lớp mình quản lý và tạo học liệu miễn phí; Student trong lớp nhìn thấy, còn Student ngoài lớp không thấy và không thể tải bằng cách gửi ID trực tiếp. Học liệu có phạm vi “Mọi sinh viên” chỉ hiển thị sau khi xuất bản.
3. Tạo một tài liệu theo ngưỡng XP và một tài liệu tính GP. XP đủ điều kiện không bị trừ; GP chỉ bị trừ sau xác nhận, và mở khóa/tải lại không trừ lần hai. Kiểm tra tab **Đã mở khóa**.
4. Thử tệp rỗng, MIME không khớp, PDF hỏng, phần mở rộng không hỗ trợ, tên có đường dẫn và tệp vượt 20 MB; service phải từ chối trước khi ghi dữ liệu. Ứng dụng hiện chưa tích hợp quét mã độc.
5. Administrator xem thống kê, ẩn/mở lại tài liệu, quản lý tài liệu của Teacher khác; tài liệu có lịch sử mở khóa/lượt tải chỉ được ẩn, không xóa mất lịch sử. Student và Activity Organizer không thể gọi các thao tác quản trị ở service.
6. AI hiển thị trạng thái chưa cấu hình và không gửi nội dung ra ngoài; không có câu hỏi AI nào được thêm tự động vào ngân hàng câu hỏi.

## Kiểm thử thủ công Quiz Battle theo vai trò

1. Administrator phê duyệt Teacher và Student; bảo đảm Student đã tham gia một lớp đang mở do Teacher sở hữu.
2. Teacher vào **Quiz Battle**, tạo trận và chọn lớp, chế độ, độ khó câu hỏi, khung thời gian, thời lượng, số câu, phản hồi và XP/GP.
3. Trong **Bộ câu hỏi và vận hành**, dùng **Nhập từng câu** như trước hoặc mở **Nhập câu hỏi hàng loạt**. Tải [file mẫu](assets/quiz_battle_bulk_template.txt), dán tối đa 100 câu, chọn **Phân tích danh sách câu hỏi**, xem trước và sửa/xóa câu cần thiết, rồi chọn **Lưu tất cả câu hỏi**. Câu không hợp lệ sẽ không được lưu; hệ thống không tự tạo đáp án.
   - Mỗi câu bắt đầu bằng `CÂU [số]:`; trắc nghiệm dùng các dòng `A. Nội dung` và `ĐÁP ÁN: A` hoặc `ĐÁP ÁN: A,C`.
   - Câu Đúng/Sai khai báo `LOẠI: Đúng/Sai`, dùng `A. Đúng`, `B. Sai` và `ĐÁP ÁN: A` hoặc `B`.
   - Câu nối cặp khai báo `LOẠI: Nối cặp`, tiếp theo `NỐI CẶP:` và mỗi cặp `- Vế trái | Vế phải`. Không cần dòng đáp án vì các cặp chính là đáp án.
   - `GIẢI THÍCH:`, `ĐIỂM:` và `ĐỘ KHÓ: Dễ/Trung bình/Khó` là tùy chọn; độ khó mặc định là Trung bình.
   Với Team Battle, phân đội thủ công (mọi sinh viên đúng một đội) hoặc để hệ thống chia đội khi mở trận.
4. Teacher có thể tạm dừng rồi tiếp tục trận đã xuất bản hoặc đóng trận. Student vào **Quiz Battle**, chọn trận đã giao hoặc nhập mã phòng rồi bắt đầu lượt.
5. Student trả lời các câu hỏi trước khi đồng hồ lưu trong SQLite hết giờ; tải lại trình duyệt khi đang làm để xác minh lượt và thời hạn được khôi phục. Đáp án không được hiển thị trước khi trả lời.
6. Sau khi hoàn tất, kiểm tra điểm/thời gian/hạng, XP/GP và huy hiệu. Thử gửi lại câu trả lời hoặc tải lại trang; điểm và sổ thưởng không được ghi trùng.
7. Với Boss Challenge, dùng câu trả lời đúng để giảm máu Boss; với Team Battle, xác minh điểm đóng góp và bảng xếp hạng đội.
8. Teacher xem tiến độ và thống kê đúng/sai theo câu hỏi. Administrator kiểm tra danh sách trận, đóng/tạm khóa nội dung và xử lý báo cáo. Trang **Nhân vật RPG** phải hiển thị lịch sử XP/GP Quiz Battle.

## Kiểm thử thủ công Game Center (giai đoạn 1)

1. Teacher mở **Quiz Battle**, tạo trò chơi và chọn **Memory Match** hoặc **Dungeon Challenge**. Chọn độ khó của trò chơi, lớp tham gia, thời gian mở/đóng và phần thưởng; thêm đủ câu hỏi có cùng độ khó rồi phát hành.
2. Với **Memory Match**, Student mở **Game học tập**, bắt đầu lượt và ghép thẻ câu hỏi–đáp án. Thử ghép sai, tải lại trang giữa lượt, sau đó hoàn tất tất cả cặp; xác minh lượt lật, kết quả, lịch sử và bảng xếp hạng.
3. Với **Dungeon Challenge**, trả lời đúng để giảm máu quái vật; thử ba câu sai để xác minh sinh lực về 0 và trận thua. Hoàn tất một lượt thắng, kiểm tra trạng thái kết thúc, XP/GP và huy hiệu nếu đủ điều kiện.
4. Teacher xem thống kê trong **Game học tập**; Student không được xem lượt chơi/kết quả của học sinh ngoài lớp hoặc sửa điểm, XP/GP. Tải lại trang kết quả và xác nhận phần thưởng không bị cộng lần hai.
5. Chạy `python -m unittest discover -s tests -p test_learning_games.py -v` để kiểm tra luật chơi, migration SQLite, phân quyền và chống nhận thưởng trùng.

## Kiểm thử thủ công Leaderboard theo vai trò

1. Administrator mở **Leaderboard**, kiểm tra bảng toàn hệ thống và lọc theo lớp hoặc sự kiện. Xác minh tiêu chí XP, GP, nhiệm vụ, điểm trò chơi và huy hiệu.
2. Student mở **Leaderboard**, chuyển giữa toàn hệ thống và lớp đã tham gia; tìm sinh viên theo tên, xem hồ sơ thành tích, huy hiệu và lịch sử thứ hạng. Email không được hiển thị.
3. Teacher chọn một lớp mình phụ trách. Thử mở lớp của giáo viên khác bằng tài khoản hoặc gọi service trực tiếp; thao tác phải bị từ chối.
4. Activity Organizer chọn sự kiện do mình tổ chức và kiểm tra XP/GP từ nhiệm vụ của sự kiện. Thử truy cập sự kiện của Organizer khác; thao tác phải bị từ chối và hồ sơ không tiết lộ XP/GP toàn tài khoản hay lớp khác.
5. Chọn tuần, tháng và khoảng ngày tùy chỉnh cho học kỳ/mùa. Khi kỳ tuần/tháng kết thúc, danh hiệu Top 3 xuất hiện trong lịch sử; tải lại nhiều lần không tạo danh hiệu trùng hoặc làm thay đổi ví XP/GP.
6. Thay đổi XP/GP, hoàn thành nhiệm vụ hoặc kết thúc lượt chơi trong dữ liệu kiểm thử; tải lại bảng để xác minh thứ hạng lấy dữ liệu mới từ SQLite và thông báo khi thứ hạng cá nhân tăng.
7. Chạy `python -m unittest discover -s tests -p test_leaderboard.py -v` để kiểm tra dữ liệu, bộ lọc thời gian, lịch sử, phần thưởng danh hiệu và phân quyền.

## Cấu trúc dự án

```text
main.py                 Điểm vào và điều hướng ứng dụng
database.py             Kết nối, khởi tạo và truy vấn SQLite; lớp học và thành viên
quest_service.py        Schema/migration Quest, quyền, nộp/chấm bài và sổ thưởng XP/GP
achievement_service.py  Huy hiệu thành tích tự cấp và phân quyền xem theo lớp
quiz_service.py         Schema/migration Quiz Battle, câu hỏi, đồng hồ, lượt chơi và thưởng
leaderboard_service.py  Tổng hợp xếp hạng, phạm vi quyền, danh hiệu kỳ và lịch sử hạng
pages/modules/games.py  Game Center, Memory Match, Dungeon Challenge và thống kê
pages/modules/leaderboards.py Giao diện Leaderboard theo vai trò, tiêu chí và thời gian
character_service.py    Hồ sơ nhân vật, tủ đồ, mở khóa và kiểm tra quyền truy cập
character_art.py        Tạo và ghép lớp PNG chibi RGBA
character_ui.py         Hiển thị nhân vật ở RPG, Dashboard, Quest Board và Quiz Battle
quiz_bulk_import.py     Phân tích cú pháp và kiểm tra câu hỏi nhập hàng loạt
auth_service.py         Xác thực, kiểm tra mật khẩu và tạo Administrator đầu tiên
create_administrator.py Script tương tác khởi tạo Administrator đầu tiên
pages/                  Các trang chức năng Streamlit
pages/modules/quiz_battle.py Giao diện Quiz Battle theo vai trò
pages/modules/knowledge_store.py Cửa hàng, kho đồ, trang bị và lịch sử phần thưởng
pages/modules/visual_components.py Banner dùng chung, ảnh bìa và gợi ý tab trên mobile
assets/characters/      Lớp PNG chibi và hướng dẫn bổ sung ảnh
assets/visuals/         Minh họa fantasy cục bộ cho trang chủ, game và học liệu
styles/theme.css        Hệ thống màu, banner và tương tác giao diện tùy chỉnh
requirements.txt        Khai báo thư viện Python
assets/quiz_battle_bulk_template.txt Mẫu cú pháp nhập câu hỏi Quiz Battle
eduquest.db             Cơ sở dữ liệu hiện có; migration chỉ bổ sung bảng/cột
```

## Mở rộng

Các minh họa trong `assets/visuals/` là PNG cục bộ do EDUQUEST tạo, không tải từ dịch vụ ngoài; nếu một ảnh bìa riêng bị thiếu, giao diện dùng ảnh thế giới mặc định. Bảng màu và kiểu chữ dùng `.streamlit/config.toml`, còn `styles/theme.css` chỉ bổ sung banner, trạng thái và hiệu ứng responsive. Thư mục `assets/characters/` giữ nguyên các lớp ảnh nhân vật và hướng dẫn bổ sung ảnh. Quest được lưu trong `quests`; phạm vi lớp, sự kiện, nhóm, bài nộp, hồ sơ XP/GP và lịch sử thưởng dùng các bảng riêng. `Team Quest` hiện hỗ trợ nhóm theo lớp hoặc sự kiện; tính năng lặp tự động theo lịch, upload tệp nhiệm vụ và nhóm nâng cao vẫn là phần mở rộng tương lai.
