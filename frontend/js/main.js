// Frontend Application Logic
document.addEventListener('DOMContentLoaded', () => {
    // 1. Taglərin seçilməsi effekti
    const tags = document.querySelectorAll('.tag');
    tags.forEach(tag => {
        tag.addEventListener('click', () => {
            // Əgər ancaq tək seçim olmasını istəyirsinizsə:
            // tags.forEach(t => t.classList.remove('active'));
            tag.classList.toggle('active');
        });
    });

    // 2. Axtarış funksiyası üçün simulyasiya
    const searchBtn = document.querySelector('.btn-search');
    const searchInput = document.querySelector('.search-input');
    
    if (searchBtn && searchInput) {
        searchBtn.addEventListener('click', () => {
            const query = searchInput.value.trim();
            if (query) {
                console.log(`Axtarılır: ${query}`);
                // Növbəti səhifəyə yönləndirmək olar, interfeysi görmək üçün alert:
                // alert(`Axtarış: ${query}`);
            }
        });
    }
});