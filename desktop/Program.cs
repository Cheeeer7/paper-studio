// J7 Surf, Joseph Altieri, MIT (LICENSE-J7.txt). Paper Studio port.
using System;
using System.Windows.Forms;

namespace Surf
{
    internal static class Program
    {
        /// <summary>
        /// The main entry point for the application.
        /// </summary>
        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SurfUI());
        }
    }
}
