
document.addEventListener("DOMContentLoaded", function () {

    // Inputs marked with data-min-today cannot be set before today.
    // date inputs take 'YYYY-MM-DD'; datetime-local inputs need a time too.
    const today = localDateToday();

    document
        .querySelectorAll("[data-min-today]")
        .forEach(function (input) {
            input.min = input.type === "datetime-local" ? today + "T00:00" : today;
        });

    // Account menu: close it when clicking anywhere outside it.
    const accountMenu = document.querySelector(".account-menu");

    if (accountMenu) {
        document.addEventListener("click", function (event) {
            if (!accountMenu.contains(event.target)) {
                accountMenu.removeAttribute("open");
            }
        });
    }

});


function localDateToday() {
    const today = new Date();

    return [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");
}
