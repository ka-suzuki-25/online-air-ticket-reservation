
document.addEventListener("DOMContentLoaded", function () {

    // Departure and return dates cannot be set before today.
    const today = localDateToday();

    document
        .querySelectorAll('input[name="dep_date"], input[name="return_date"]')
        .forEach(function (dateInput) {
            dateInput.min = today;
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
