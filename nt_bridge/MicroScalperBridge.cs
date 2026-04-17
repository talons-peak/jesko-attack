#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Xml.Serialization;
using NinjaTrader.Cbi;
using NinjaTrader.Gui;
using NinjaTrader.Gui.Chart;
using NinjaTrader.Gui.SuperDom;
using NinjaTrader.Gui.Tools;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using NinjaTrader.Core.FloatingPoint;
using NinjaTrader.NinjaScript.Indicators;
using NinjaTrader.NinjaScript.DrawingTools;
#endregion

namespace NinjaTrader.NinjaScript.Indicators
{
    public class MicroScalperBridge : Indicator
    {
        private string bridgeDir;
        private string candleFile;
        private string tickFile;
        private DateTime lastBarTime;
        private bool isRealtime;

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Description = "Bridges MNQ data to Python micro scalper bot";
                Name = "MicroScalperBridge";
                Calculate = Calculate.OnEachTick;
                IsOverlay = true;
                BridgePath = @"C:\Users\talon\trading\jesko-attack\nt_bridge";
            }
            else if (State == State.Configure)
            {
                bridgeDir = BridgePath;
                candleFile = Path.Combine(bridgeDir, "candles.csv");
                tickFile = Path.Combine(bridgeDir, "tick.csv");
                isRealtime = false;

                if (!Directory.Exists(bridgeDir))
                    Directory.CreateDirectory(bridgeDir);

                lastBarTime = DateTime.MinValue;
            }
            else if (State == State.Historical)
            {
                // Clear files when indicator loads so we start fresh
                try
                {
                    File.WriteAllText(candleFile, "timestamp,open,high,low,close,volume\n");
                    File.WriteAllText(tickFile, "");
                }
                catch { }
            }
            else if (State == State.Realtime)
            {
                // Only start writing once we're processing live data
                isRealtime = true;
            }
        }

        protected override void OnBarUpdate()
        {
            // Skip all historical bars — only write live data
            if (!isRealtime) return;
            if (CurrentBar < 1) return;

            // Write tick price on every update
            try
            {
                File.WriteAllText(tickFile, Close[0].ToString("F2"));
            }
            catch { }

            // Write completed candle when a new bar starts
            if (IsFirstTickOfBar && Time[1] != lastBarTime)
            {
                lastBarTime = Time[1];
                try
                {
                    string line = string.Format("{0},{1:F2},{2:F2},{3:F2},{4:F2},{5}\n",
                        Time[1].ToString("yyyy-MM-dd HH:mm:ss"),
                        Open[1], High[1], Low[1], Close[1], (long)Volume[1]);
                    File.AppendAllText(candleFile, line);
                }
                catch { }
            }
        }

        #region Properties
        [NinjaScriptProperty]
        [Display(Name = "Bridge Path", Description = "Path to nt_bridge folder", Order = 1,
                 GroupName = "Settings")]
        public string BridgePath { get; set; }
        #endregion
    }
}
